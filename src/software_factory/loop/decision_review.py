"""How the workflow runs the decision reviewer on the disagreements and decisions listed
with the work, and on the protected files the work changes."""

from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.github.listed_calls import (
    DECISIONS,
    DISAGREEMENTS,
    PROTECTED_FILES,
    decision_lines,
    disagreement_lines,
    protected_file_lines,
)
from software_factory.loop.findings import decision_reviewer_findings
from software_factory.loop.job_list import from_json
from software_factory.loop.messages import decision_reviewer_message
from software_factory.loop.progress import role_job
from software_factory.loop.reviewers import Review, Reviewer, ReviewerStart, job_copy
from software_factory.roles.decision_reviewer import (
    DECISION_REVIEWER,
    DecisionReviewerResult,
    decision_reviewer,
)
from software_factory.roles.quality_reviewer import UNCOMMITTED_CHANGES

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.loop.messages import ReviewedWork
    from software_factory.loop.protected_files import ChangedProtectedFile
    from software_factory.loop.reviewers import ReviewContext
    from software_factory.roles.implementer import Decision, DocCodeDisagreement
    from software_factory.roles.workflow_tool import WorkflowTool


def listed_text(
    disagreements: Sequence[DocCodeDisagreement],
    decisions: Sequence[Decision],
    protected_files: Sequence[ChangedProtectedFile] = (),
) -> str:
    """The implementer's lists, and the protected files the work changes with the
    implementer's reason for each, as the sections the PR's description gives them
    under (FR-19, FR-20, FR-647-3). Leaves out a list that has nothing in it."""
    sections = {
        DISAGREEMENTS: disagreement_lines(disagreements),
        DECISIONS: decision_lines(decisions),
        PROTECTED_FILES: protected_file_lines(protected_files),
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
    """Runs the decision reviewer on the disagreements, the decisions and the changed
    protected files in `listed`, in a review copy of its own of the review diff
    (TD-23), and hands back its review.

    A review whose finish a resumed run's job list holds is handed back in place of
    running the decision reviewer again (TD-381-6).
    """
    finished = review_context.resumed.finished.get(DECISION_REVIEWER)
    if finished is not None:
        return finished
    user = review_context.role_users.decision_reviewer
    session = review_context.resumed.sessions.get(DECISION_REVIEWER)
    with role_job(review_context.progress, DECISION_REVIEWER) as end:
        async with job_copy(review_context, user, session) as path:
            start = ReviewerStart(
                review_context.runner,
                # Meets TR-648-1, which gives it which checks passed, as TR-21 does the
                # doc reviewer.
                decision_reviewer_message(work, listed, checks_passed=True),
                path,
                user,
                review_context.turn_budgets,
                review_context.has_parent_issue,
                session,
            )
            review = await decision_review(start, issue_tool)
            end(review.how_it_ended())
            return review


async def decision_review(start: ReviewerStart, issue_tool: WorkflowTool) -> Review:
    # No project setup, which TR-526-1 asks for only when a role's shell isn't limited
    # to set commands.
    definition = replace(
        decision_reviewer(UNCOMMITTED_CHANGES, issue_tool),
        turn_budget=start.turn_budgets.decision_reviewer,
    )
    return decision_review_of((await start.run(definition)).result)


def decision_review_of(result: DecisionReviewerResult) -> Review:
    return Review(DECISION_REVIEWER, result, decision_reviewer_findings(result))


def decision_reviewer_with(issue_tool: WorkflowTool) -> Reviewer:
    """The decision reviewer, reading the project's issues through `issue_tool`
    (TD-590-1). The message that starts it is to be `decision_reviewer_message`'s."""
    return Reviewer(
        DECISION_REVIEWER,
        lambda start: decision_review(start, issue_tool),
        lambda users: users.decision_reviewer,
        lambda result: decision_review_of(from_json(DecisionReviewerResult, result)),
    )
