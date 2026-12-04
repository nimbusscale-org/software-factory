import asyncio
import shutil
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.github.board import Moment, move_issue
from software_factory.github.issue import post_comment
from software_factory.loop.acceptance import PlannerTestFiles, add_planner_tests
from software_factory.loop.plan_comment import plan_comment
from software_factory.loop.planning import (
    PlannerQuestions,
    PlanningContext,
    UnsettledPlan,
    plan_issue,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from software_factory.git.working_copy import WorkingCopy
    from software_factory.github.api import GraphQL
    from software_factory.loop.acceptance import AcceptanceTests

UNSETTLED_REASON = (
    "The plan reviewer didn't pass the issue's plan in its second review, so the plan"
    " is unsettled, and waits on the owner to settle it. The plan comment says why."
)


@dataclass(frozen=True)
class PlanToBuild:
    """A plan the planning phase settled and posted, which the run builds to."""

    # The plan comment's text.
    comment: str
    # The issue's acceptance tests, the planner's among them, or None when it has none.
    acceptance: AcceptanceTests | None


async def planning_phase(
    graphql: GraphQL, context: PlanningContext, copy: WorkingCopy
) -> PlanToBuild | str:
    """Runs the planning phase on the run's issue. Hands back the plan it settled, or
    why the run ends after it.

    `copy` is the run's working copy, which gets the planner's acceptance test files'
    commit.
    """
    issue = context.issue
    # Meets FR-156.
    await move_issue(graphql, issue, Moment.PLANNING_STARTED)
    outcome = await plan_issue(context)
    if isinstance(outcome, PlannerQuestions):
        # Meets FR-132 and FR-133.
        return questions_reason(outcome.questions)
    if isinstance(outcome, UnsettledPlan):
        comment = plan_comment(
            outcome.plan, outcome.spec_diff, outcome.declined, outcome.reason
        )
        # Meets FR-150 for an unsettled plan.
        await post_comment(graphql, issue.id, comment)
        # Meets FR-147.
        return UNSETTLED_REASON
    # Written before the push, so a plan the run ends on for its length (FR-153) puts
    # no test file on the acceptance branch.
    comment = plan_comment(outcome.plan, outcome.spec_diff, outcome.declined, None)
    # Meets FR-149.
    files = PlannerTestFiles(outcome.test_files, outcome.executable)
    acceptance = await add_planner_tests(copy, issue.number, context.acceptance, files)
    # Meets FR-150 for a settled plan. After the push, so a settled plan comment never
    # names a test file the acceptance branch doesn't have.
    await post_comment(graphql, issue.id, comment)
    return PlanToBuild(comment, acceptance)


def questions_reason(questions: list[str]) -> str:
    listed = "\n".join(f"- {question}" for question in questions)
    return (
        "The planner needs the owner's answers to these questions before it can plan"
        f" the issue's work:\n\n{listed}"
    )


@asynccontextmanager
async def planning_home(path: Path) -> AsyncIterator[Path]:
    """`path`, as the folder the planner's copy goes in, removed when the block ends."""
    try:
        yield path
    except BaseException:
        # A failed removal here would replace the error the block raised, which says
        # why the run ends.
        await asyncio.to_thread(shutil.rmtree, path, ignore_errors=True)
        raise
    if await asyncio.to_thread(path.exists):
        await asyncio.to_thread(shutil.rmtree, path)
