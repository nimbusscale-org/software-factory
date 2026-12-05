"""Running the planner or the plan reviewer on an eval case once, up to its first
result, as the planning loop starts it (TR-38, TR-47)."""

import asyncio
import shutil
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.evals.case import PLANNER_NAME
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.repo import MAIN, planning_repo
from software_factory.evals.role import ROLE_JOB_ERRORS, role_run
from software_factory.git.command import CommitId, git
from software_factory.git.working_copy import Remote, bare_clone
from software_factory.loop.planning import PlannerSession, PlanningContext, PlanReviewer
from software_factory.loop.planning_copies import (
    branch_copy,
    fork_point,
    plan_review_copy,
)
from software_factory.role_users import share_tree
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.planner import planner_message

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from software_factory.evals.case import EvalCase
    from software_factory.evals.role import RoleRun
    from software_factory.loop.planning_copies import RoleCopy
    from software_factory.role_users import RoleUsers
    from software_factory.roles.plan_reviewer import PlanReviewerResult
    from software_factory.roles.planner import PlannerResult
    from software_factory.roles.run import RoleRunner


async def run_planning_role(
    case: EvalCase, runner: RoleRunner, users: RoleUsers, agent_list: Path
) -> RoleRun:
    """Starts the eval case's role, the planner or the plan reviewer, as the planning
    loop starts it, and ends with its first result.

    `agent_list` is the list of roles `runner` keeps.
    """
    role = case.role
    if role is None or role.blueprint is None:
        message = "The planning loop always starts its role on a blueprint."
        raise ValueError(message)
    async with planning_repo(case) as repo, temporary_folder() as home:
        context = PlanningContext(
            remote=Remote(url=str(repo.path)),
            head_branch=repo.head_branch,
            base_branch=MAIN,
            blueprint=role.blueprint,
            issue=role.pull_request_issue,
            settings=factory_config().settings,
            runner=runner,
            role_users=users,
            # Meets TD-61.
            issue_tool=fake_issue_tool(role.issues),
            pull_request_tool=fake_pull_request_tool(role.pull_requests),
            home=home,
        )
        if role.role_name == PLANNER_NAME:
            await refuse_changes_left(case, repo.path)
            return await run_planner(context, agent_list)
        return await run_plan_reviewer(context, repo.path, agent_list)


async def refuse_changes_left(case: EvalCase, repo: Path) -> None:
    """Raises EvalCaseError when the eval case's script left changes not committed in
    `repo`, since the planner's copy is cloned from `repo`'s commits and wouldn't hold
    them."""
    if await git("status", "--porcelain", "--untracked-files=all", cwd=repo):
        message = (
            f"{case.place_files} left changes not committed. For the planner, it"
            " commits the draft blueprint on the PR's head branch, and leaves no"
            " other change."
        )
        raise EvalCaseError(message)


async def run_planner(context: PlanningContext, agent_list: Path) -> RoleRun:
    """Starts the planner in its own copy of the PR's head branch, and reads the diff
    of what it changed there (TD-423-1)."""
    handed_back: PlannerResult | None = None
    error = None
    diff = None
    try:
        async with (
            bare_clone(context.remote) as clone,
            branch_copy(
                clone,
                context.head_branch,
                context.home / "planner" / "copy",
                context.role_users.planner,
            ) as copy,
        ):
            start = CommitId(
                await git("rev-parse", "HEAD", cwd=copy.path, user=copy.user)
            )
            try:
                handed_back = await PlannerSession(context, copy).answer(
                    planner_message(context.blueprint, context.issue)
                )
            except ROLE_JOB_ERRORS as role_error:
                error = str(role_error)
            diff = await changes(copy, start)
    except ROLE_JOB_ERRORS as role_error:
        error = error or str(role_error)
    return role_run(handed_back, error, agent_list, diff)


async def changes(copy: RoleCopy, start: CommitId) -> str:
    """The diff from `start` to the files in the copy, each file git doesn't ignore
    included."""
    await git("add", "--all", cwd=copy.path, user=copy.user)
    return await git(
        *("diff", "--cached", "--no-color", "--no-ext-diff", "--no-textconv", start),
        cwd=copy.path,
        user=copy.user,
    )


async def run_plan_reviewer(
    context: PlanningContext, repo: Path, agent_list: Path
) -> RoleRun:
    """Starts the plan reviewer's first review of the PR's changes, with the changes
    the eval case's script left in `repo`'s working tree as the planner's."""
    users = context.role_users
    handed_back: PlanReviewerResult | None = None
    error = None
    try:
        async with bare_clone(context.remote) as clone:
            start = await fork_point(clone, context.base_branch, context.head_branch)
            async with (
                branch_copy(
                    clone,
                    context.head_branch,
                    context.home / "planner" / "copy",
                    users.planner,
                ) as planner_copy,
                plan_review_copy(
                    clone, context.head_branch, users.plan_reviewer
                ) as review_copy,
            ):
                await write_changes_left(repo, planner_copy)
                reviewer = PlanReviewer(context, planner_copy, review_copy, start)
                handed_back = await reviewer.first_review()
    except ROLE_JOB_ERRORS as role_error:
        error = str(role_error)
    return role_run(handed_back, error, agent_list)


async def write_changes_left(repo: Path, copy: RoleCopy) -> None:
    """Writes the changes not committed in `repo` into `copy`, not committed, where
    `copy` is at `repo`'s last commit."""
    with tempfile.TemporaryDirectory(prefix="changes-left-") as staging_folder:
        staging = Path(staging_folder)
        patch = staging / "changes.patch"
        # Staged, so the patch holds the new files too.
        await git("add", "--all", cwd=repo)
        await git(
            *("diff", "--cached", "--binary", "--no-color", "--no-ext-diff"),
            *("--no-textconv", f"--output={patch}", "HEAD"),
            cwd=repo,
        )
        if not await asyncio.to_thread(patch_has_changes, patch):
            return
        # mkdtemp makes a folder only its owner can read, so the copy's user gets it
        # through its group.
        await asyncio.to_thread(share_tree, staging, copy.user)
        await git("apply", "--", str(patch), cwd=copy.path, user=copy.user)


def patch_has_changes(patch: Path) -> bool:
    return patch.is_file() and patch.stat().st_size > 0


@asynccontextmanager
async def temporary_folder() -> AsyncIterator[Path]:
    """A new folder, removed when the block ends."""
    folder = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix="planning-role-"))
    try:
        yield folder
    finally:
        await asyncio.to_thread(shutil.rmtree, folder, ignore_errors=True)
