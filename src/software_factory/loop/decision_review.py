"""How the workflow runs the decision reviewer on the disagreements and decisions listed
with the work."""

from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.github.listed_calls import (
    DECISIONS,
    DISAGREEMENTS,
    decision_lines,
    disagreement_lines,
)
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
    from software_factory.roles.implementer import Decision, DocCodeDisagreement
    from software_factory.roles.workflow_tool import WorkflowTool


def listed_text(
    disagreements: Sequence[DocCodeDisagreement], decisions: Sequence[Decision]
) -> str:
    """The implementer's lists, as the sections the PR's description gives them under
    (FR-19, FR-20). Leaves out a list that has nothing in it."""
    sections = {
        DISAGREEMENTS: disagreement_lines(disagreements),
        DECISIONS: decision_lines(decisions),
    }
    return "\n\n".join(
        f"## {heading}\n\n" + "\n".join(lines)
        for heading, lines in sections.items()
        if lines
    )


async def run_decision_reviewer(
    review_context: ReviewContext,
    work: ReviewedWork,
    listed: str,
    issue_tool: WorkflowTool,
) -> Review:
    """Runs the decision reviewer on the disagreements and decisions in `listed`, in a
    review copy of its own of the review diff (TD-23), and hands back its review."""
    user = review_context.role_users.decision_reviewer
    session = review_context.resumed.sessions.get(DECISION_REVIEWER)
    # No project setup, which TR-526-1 asks for only when a role's shell isn't limited
    # to set commands.
    async with job_copy(review_context, user, session) as path:
        definition = replace(
            decision_reviewer(UNCOMMITTED_CHANGES, issue_tool),
            turn_budget=review_context.turn_budgets.decision_reviewer,
        )
        message = decision_reviewer_message(work, listed)
        runner = review_context.runner
        if session is None:
            outcome = await runner.start(definition, message, path, user)
        else:
            outcome = await runner.carry_on(definition, message, path, user, session)
    result = outcome.result
    return Review(DECISION_REVIEWER, result, decision_reviewer_findings(result))
