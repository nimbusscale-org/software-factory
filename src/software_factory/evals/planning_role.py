"""Running the planner or the plan reviewer on an eval case once (TR-38, TR-47)."""

import asyncio
import shutil
import tempfile
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.evals.case import PLANNER_NAME
from software_factory.evals.repo import MAIN, pull_request_repo
from software_factory.evals.role import ROLE_JOB_ERRORS, role_run
from software_factory.git.command import CommitId, git
from software_factory.git.working_copy import Remote, bare_clone
from software_factory.loop.plan_reviews import PlanReviewer
from software_factory.loop.planning import PlannerSession, PlanningContext
from software_factory.loop.planning_copies import (
    branch_copy,
    fork_point,
    plan_review_copy,
)
from software_factory.role_users import share_tree
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.planner import PullRequestIssue, planner_message

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from software_factory.evals.case import EvalCase, RoleRuns
    from software_factory.evals.role import RoleRun
    from software_factory.loop.planning_copies import RoleCopy
    from software_factory.role_users import RoleUsers
    from software_factory.roles.definition import ResultModel
    from software_factory.roles.run import RoleRunner

DIFF_OPTIONS = ("--no-color", "--no-ext-diff", "--no-textconv")


@dataclass(frozen=True)
class PlanningRoleContext:
    runner: RoleRunner
    agent_list: Path
    role_users: RoleUsers


async def run_planning_role(
    case: EvalCase, role: RoleRuns, planning_role: PlanningRoleContext
) -> RoleRun:
    """Runs the eval case's role, the planner or the plan reviewer, up to its first
    result."""
    if role.blueprint is None:
        message = f"A role run of the {role.name} needs the blueprint the PR changes."
        raise ValueError(message)
    async with (
        pull_request_repo(case) as repo,
        bare_clone(Remote(str(repo.path))) as clone,
        temporary_folder("planning-role-") as home,
    ):
        context = PlanningContext(
            remote=Remote(str(repo.path)),
            head_branch=repo.head_branch,
            base_branch=MAIN,
            blueprint=role.blueprint,
            issue=pull_request_issue(role),
            settings=factory_config().settings,
            runner=planning_role.runner,
            role_users=planning_role.role_users,
            # Meets TD-61.
            issue_tool=fake_issue_tool(role.issues),
            pull_request_tool=fake_pull_request_tool(role.pull_requests),
            home=home,
        )
        agent_list = planning_role.agent_list
        if role.role_name == PLANNER_NAME:
            return await run_planner(context, clone, agent_list)
        return await run_plan_reviewer(context, clone, repo.path, agent_list)


def pull_request_issue(role: RoleRuns) -> PullRequestIssue | None:
    """The PR's issue, or None when the eval case has no issue.md."""
    if role.issue_number is None or role.issue_body is None:
        return None
    return PullRequestIssue(number=role.issue_number, body=role.issue_body)


async def run_planner(
    context: PlanningContext, clone: Path, agent_list: Path
) -> RoleRun:
    """Starts the planner in its own copy of the head branch of the bare clone at
    `clone`, up to its first result, and reads the diff of what it changed in its copy
    (TD-423-1)."""
    head = CommitId(
        await git("rev-parse", f"refs/heads/{context.head_branch}", cwd=clone)
    )
    path = context.home / "copy"
    handed_back: ResultModel | None = None
    error = None
    diff = None
    try:
        async with branch_copy(
            clone, context.head_branch, path, context.role_users.planner
        ) as copy:
            message = planner_message(context.blueprint, context.issue)
            try:
                handed_back = await PlannerSession(context, copy).answer(message)
            except ROLE_JOB_ERRORS as role_error:
                error = str(role_error)
            # Whether or not the planner's job aborted, so the summary keeps what it
            # changed.
            diff = await changes(copy, head)
    except ROLE_JOB_ERRORS as role_error:
        error = error or str(role_error)
    return role_run(handed_back, error, agent_list, diff)


async def changes(copy: RoleCopy, start: CommitId) -> str:
    """The diff from `start` to the files in the copy, each file git doesn't ignore
    included, whether it was committed or not."""
    await git("add", "--all", cwd=copy.path, user=copy.user)
    return await git(
        *("diff", "--cached", *DIFF_OPTIONS, start), cwd=copy.path, user=copy.user
    )


async def run_plan_reviewer(
    context: PlanningContext, clone: Path, repo: Path, agent_list: Path
) -> RoleRun:
    """Starts the plan reviewer on the PR's changes with the planner's changes, up to
    its first review.

    The planner's changes are the ones the eval case's script leaves in the working
    tree of its repo at `repo`. `clone` is a bare clone of that repo.
    """
    users = context.role_users
    handed_back: ResultModel | None = None
    error = None
    try:
        start = await fork_point(clone, context.base_branch, context.head_branch)
        async with branch_copy(
            clone, context.head_branch, context.home / "copy", users.planner
        ) as planner_copy:
            await write_changes(repo, planner_copy)
            async with plan_review_copy(
                clone, context.head_branch, users.plan_reviewer
            ) as review_copy:
                reviewer = PlanReviewer(context, planner_copy, review_copy, start)
                changes = await reviewer.planner_changes()
                handed_back = await reviewer.first_review(changes.diff)
    except ROLE_JOB_ERRORS as role_error:
        error = str(role_error)
    return role_run(handed_back, error, agent_list)


async def write_changes(repo: Path, copy: RoleCopy) -> None:
    """Writes the changes in the working tree of the repo at `repo` into the copy, not
    committed, each file git doesn't ignore included.

    The copy's user applies them as a patch, since the copy belongs to that user. The
    patch is binary, so it keeps each file's bytes and mode, and a symlink as a symlink.
    """
    await git("add", "--all", cwd=repo)
    with tempfile.TemporaryDirectory(prefix="planner-changes-") as staging_folder:
        staging = Path(staging_folder)
        patch = staging / "changes.patch"
        await git(
            *("diff", "--cached", "--binary", *DIFF_OPTIONS, f"--output={patch}"),
            "HEAD",
            cwd=repo,
        )
        # git apply refuses a patch that holds no change.
        if not (await asyncio.to_thread(patch.stat)).st_size:
            return
        await asyncio.to_thread(share_tree, staging, copy.user)
        await git("apply", "--", str(patch), cwd=copy.path, user=copy.user)


@asynccontextmanager
async def temporary_folder(prefix: str) -> AsyncIterator[Path]:
    """A new folder, removed when the block ends."""
    folder = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix=prefix))
    try:
        yield folder
    finally:
        await asyncio.to_thread(shutil.rmtree, folder, ignore_errors=True)
