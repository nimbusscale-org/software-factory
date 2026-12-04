"""The planning phase in a run: the issue's move on the board, the planning loop, and
the plan comment for how the loop ends."""

import asyncio
import shutil
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from software_factory.github.board import Moment, move_issue
from software_factory.github.issue import post_comment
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

    from software_factory.github.api import GraphQL

UNSETTLED_REASON = (
    "The plan reviewer didn't pass the issue's plan in its second review, so the plan"
    " is unsettled, and waits on the owner to settle it. The plan comment says why."
)
SETTLED_REASON = (
    "The planning phase settled the issue's plan, but a run can't yet build to a plan"
    " settled in it, so the plan isn't posted. A later run on the issue plans it again."
)


async def planning_phase(graphql: GraphQL, context: PlanningContext) -> str:
    """Runs the planning phase on the run's issue, and hands back why the run ends after
    it."""
    issue = context.issue
    # Meets FR-156.
    await move_issue(graphql, issue, Moment.PLANNING_STARTED)
    outcome = await plan_issue(context)
    if isinstance(outcome, PlannerQuestions):
        # Meets FR-132 and FR-133.
        return questions_reason(outcome.questions)
    if isinstance(outcome, UnsettledPlan):
        # Raises PlanCommentTooLongError for a plan too long for a comment (FR-153).
        comment = plan_comment(
            outcome.plan, outcome.spec_diff, outcome.declined, outcome.reason
        )
        # Meets FR-150 for an unsettled plan.
        await post_comment(graphql, issue.id, comment)
        # Meets FR-147.
        return UNSETTLED_REASON
    return SETTLED_REASON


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
    finally:
        if await asyncio.to_thread(path.exists):
            await asyncio.to_thread(shutil.rmtree, path)
