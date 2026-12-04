"""Running the planner or the plan reviewer on an eval case once, as a run's planning
phase starts it (TR-38, TR-47)."""

import asyncio
import shutil
import tempfile
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.evals.case import PLANNER_NAME
from software_factory.evals.role import ROLE_JOB_ERRORS, ended_run
from software_factory.git.working_copy import Remote
from software_factory.loop.plan_messages import first_review_message, planner_message
from software_factory.loop.plan_review_copy import plan_review_copy
from software_factory.loop.planner_copy import planner_copy
from software_factory.loop.planner_test_files import is_repo_path, read_file, spec_diff
from software_factory.role_users import RoleCommandError
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import plan_reviewer
from software_factory.roles.planner import planner

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from pydantic import JsonValue

    from software_factory.config import TurnCaps
    from software_factory.evals.case import RoleRuns
    from software_factory.evals.role import RoleRun
    from software_factory.loop.planner_copy import PlannerCopy
    from software_factory.role_users import RoleUsers
    from software_factory.roles.planner import PlannerResult
    from software_factory.roles.run import RoleRunner


@dataclass(frozen=True)
class PlanningRoleContext:
    runner: RoleRunner
    # The eval case's repo. The role's copy is cloned from its default branch.
    repo: Path
    turn_caps: TurnCaps
    role_users: RoleUsers


async def run_planning_role(
    role: RoleRuns, context: PlanningRoleContext, agent_list: Path
) -> RoleRun:
    """Runs the eval case's role, the planner or the plan reviewer, up to its first
    result, in a copy of its own, as a run's planning phase starts it.

    `agent_list` is the list of roles the context's runner keeps.
    """
    if role.issue_body is None:
        message = f"A run always gives the {role.name} its issue's body."
        raise ValueError(message)
    result: JsonValue = None
    error = None
    try:
        if role.role_name == PLANNER_NAME:
            result = await run_planner(role, context, role.issue_body)
        else:
            result = await run_plan_reviewer(role, context, role.issue_body)
    except ROLE_JOB_ERRORS as role_error:
        error = str(role_error)
    return ended_run(result, error, agent_list)


async def run_planner(
    role: RoleRuns, context: PlanningRoleContext, issue_body: str
) -> JsonValue:
    """The planner's first result, with the text of each test file its plan lists and
    its edits to the default branch's files, for the judges."""
    files = role.acceptance_test_files
    definition = replace(
        # Meets TD-61.
        planner(
            fake_issue_tool(role.issues),
            fake_pull_request_tool(role.pull_requests),
            files,
        ),
        turn_cap=context.turn_caps.planner,
    )
    user = context.role_users.planner
    async with (
        temporary_folder("planner-") as home,
        planner_copy(Remote(str(context.repo)), home / "copy", user, None) as cloned,
    ):
        # The acceptance test files are on the eval case's default branch, since its
        # script makes them, where a run adds them from the acceptance branch.
        copy = replace(cloned, acceptance_test_files=files)
        outcome = await context.runner.start(
            definition, planner_message(issue_body, files), copy.path, user
        )
        diff = await spec_diff(copy)
        test_files = await written_test_files(copy, outcome.result)
    return {
        "result": outcome.result.model_dump(mode="json"),
        "test_files": test_files,
        "spec_diff": diff,
    }


async def written_test_files(
    copy: PlannerCopy, result: PlannerResult
) -> dict[str, JsonValue]:
    """The text of each test file the result's plan lists, by its path, or None for
    one the copy has no UTF-8 file at."""
    if result.plan is None:
        return {}
    texts: dict[str, JsonValue] = {}
    for file in dict.fromkeys(result.plan.test_files):
        texts[file] = None
        # A path such as `../x` could otherwise reach outside the planner's copy.
        if is_repo_path(file):
            with suppress(RoleCommandError):
                texts[file] = await read_file(copy, file)
    return texts


async def run_plan_reviewer(
    role: RoleRuns, context: PlanningRoleContext, issue_body: str
) -> JsonValue:
    """The plan reviewer's first review of the eval case's plan."""
    plan = role.plan
    if plan is None:
        message = "A run always gives the plan reviewer a plan."
        raise ValueError(message)
    definition = replace(
        # Meets TD-61.
        plan_reviewer(
            fake_issue_tool(role.issues), fake_pull_request_tool(role.pull_requests)
        ),
        turn_cap=context.turn_caps.plan_reviewer,
    )
    user = context.role_users.plan_reviewer
    # The plan's test files are on the eval case's default branch, since its script
    # makes them, where a run writes the planner's into the copy.
    async with plan_review_copy(Remote(str(context.repo)), None, user) as path:
        message = first_review_message(
            issue_body,
            [*role.acceptance_test_files, *plan.test_files],
            plan,
            role.spec_diff,
        )
        outcome = await context.runner.start(definition, message, path, user)
    return outcome.result.model_dump(mode="json")


@asynccontextmanager
async def temporary_folder(prefix: str) -> AsyncIterator[Path]:
    """A new folder, removed when the block ends."""
    folder = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix=prefix))
    try:
        yield folder
    finally:
        await asyncio.to_thread(shutil.rmtree, folder, ignore_errors=True)
