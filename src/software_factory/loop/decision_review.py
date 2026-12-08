"""How the workflow runs the decision reviewer on the disagreements and decisions the
implementer lists, and makes its review from its result."""

from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.loop.findings import decision_reviewer_findings
from software_factory.loop.messages import decision_reviewer_message
from software_factory.loop.reviewers import Review, job_copy
from software_factory.roles.decision_reviewer import (
    DECISION_REVIEWER,
    decision_reviewer,
)
from software_factory.roles.quality_reviewer import UNCOMMITTED_CHANGES

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.loop.messages import ReviewedWork
    from software_factory.loop.reviewers import ReviewContext
    from software_factory.roles.decision_reviewer import DecisionReviewerResult
    from software_factory.roles.implementer import Decision, DocCodeDisagreement
    from software_factory.roles.workflow_tool import WorkflowTool


async def run_decision_reviewer(
    *given: *tuple[
        ReviewContext,
        ReviewedWork,
        Sequence[DocCodeDisagreement],
        Sequence[Decision],
        WorkflowTool,
    ],
) -> Review:
    """Runs the decision reviewer on the disagreements and the decisions, in a review
    copy of its own of the review diff (TD-23), and hands back its review.

    It's given the review context, the work, the disagreements, the decisions and the
    issue tool, in that order.
    """
    review_context, work, disagreements, decisions, issue_tool = given
    user = review_context.role_users.decision_reviewer
    session = review_context.resumed.sessions.get(DECISION_REVIEWER)
    message = decision_reviewer_message(work, disagreements, decisions)
    async with job_copy(review_context, user, session) as path:
        # No project setup in its review copy, since its shell is limited to set
        # commands (TR-526-1).
        definition = replace(
            decision_reviewer(UNCOMMITTED_CHANGES, issue_tool),
            turn_budget=review_context.turn_budgets.decision_reviewer,
        )
        runner = review_context.runner
        if session is None:
            outcome = await runner.start(definition, message, path, user)
        else:
            outcome = await runner.carry_on(definition, message, path, user, session)
    return decision_review_of(outcome.result)


def decision_review_of(result: DecisionReviewerResult) -> Review:
    return Review(DECISION_REVIEWER, result, decision_reviewer_findings(result))
