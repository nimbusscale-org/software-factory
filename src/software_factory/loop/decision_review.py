"""How the workflow runs the decision reviewer on the disagreements and decisions listed
with the work, and keeps its review in a run."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import remove_job_copy
from software_factory.git.working_copy import reading_repo
from software_factory.github.listed_calls import (
    DECISIONS,
    DISAGREEMENTS,
    decision_lines,
    disagreement_lines,
)
from software_factory.loop.copies import decision_review_copies
from software_factory.loop.fact_check import check_facts
from software_factory.loop.findings import decision_reviewer_findings, numbered
from software_factory.loop.job_list import ROLE_JOB_KINDS, as_json, from_json
from software_factory.loop.messages import ListedWork, decision_reviewer_message
from software_factory.loop.review_list import add_entry, review_entry
from software_factory.loop.reviewers import (
    ResumedJobs,
    Review,
    ReviewContext,
    job_copy,
)
from software_factory.loop.run_context import reviewed_work, session_to_carry_on
from software_factory.roles.decision_reviewer import (
    DECISION_REVIEWER,
    DecisionReviewerResult,
    decision_reviewer,
)
from software_factory.roles.quality_reviewer import UNCOMMITTED_CHANGES

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pydantic import JsonValue

    from software_factory.git.review_copy import ReviewDiff
    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.run_context import Kept, RunContext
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
    review_context: ReviewContext, listed_work: ListedWork, issue_tool: WorkflowTool
) -> Review:
    """Runs the decision reviewer on the disagreements and decisions listed with the
    work, in a review copy of its own of the review diff (TD-23), and hands back its
    review.

    A review whose finish a resumed run's job list holds is handed back, and the
    decision reviewer doesn't run.
    """
    finished = review_context.resumed.finished.get(DECISION_REVIEWER)
    if finished is not None:
        return finished
    user = review_context.role_users.decision_reviewer
    session = review_context.resumed.sessions.get(DECISION_REVIEWER)
    # No project setup, which TR-526-1 asks for only when a role's shell isn't limited
    # to set commands.
    async with job_copy(review_context, user, session) as path:
        definition = replace(
            decision_reviewer(UNCOMMITTED_CHANGES, issue_tool),
            turn_budget=review_context.turn_budgets.decision_reviewer,
        )
        message = decision_reviewer_message(listed_work)
        runner = review_context.runner
        if session is None:
            outcome = await runner.start(definition, message, path, user)
        else:
            outcome = await runner.carry_on(definition, message, path, user, session)
    return decision_review_of(outcome.result)


def decision_review_of(result: DecisionReviewerResult) -> Review:
    return Review(DECISION_REVIEWER, result, decision_reviewer_findings(result))


def recorded_decision_review(result: JsonValue) -> Review:
    """The decision reviewer's review, from its result as its finish in a job list
    holds it."""
    return decision_review_of(from_json(DecisionReviewerResult, result))


@dataclass(frozen=True)
class ListedReview:
    """The decision reviewer's review after the round."""

    round_number: int
    diff: ReviewDiff
    # The disagreements and decisions the implementer's last result lists, as
    # `listed_text` gives them.
    listed: str
    # The place of the review's first finding, which follows every finding of the round
    # (TD-601-1).
    first_place: int


async def decision_review(
    context: RunContext, kept: Kept, listed_review: ListedReview
) -> list[NumberedFinding]:
    """Runs the decision reviewer, then the fact checker when a finding needs it, and
    keeps the review's findings with the fact checker's marks. Hands back the ones
    FR-113 counts as findings."""
    kind = ROLE_JOB_KINDS[DECISION_REVIEWER]
    job = context.jobs.next_job(kind)
    finished: dict[str, Review] = {}
    sessions: dict[str, str] = {}
    if job.handed_back is not None:
        finished[DECISION_REVIEWER] = recorded_decision_review(
            job.handed_back.get("result")
        )
    elif (session := session_to_carry_on(context.runner, job)) is not None:
        context.jobs.carried_on(kind)
        sessions[DECISION_REVIEWER] = session
    async with reading_repo(context.working_copy) as repo:
        review_context = ReviewContext(
            context.runner,
            repo,
            listed_review.diff,
            context.settings.turn_budgets,
            context.role_users,
            has_parent_issue=context.issue.parent is not None,
            copies=decision_review_copies(context.copies, listed_review.round_number),
            resumed=ResumedJobs(finished, sessions),
        )
        # Meets TR-590-1. The check step passed on the reviewed work, since FR-590-3
        # starts the review only then.
        reviewed = await run_decision_reviewer(
            review_context,
            ListedWork(
                reviewed_work(context), listed_review.listed, checks_passed=True
            ),
            context.issue_tool,
        )
        findings = numbered(
            listed_review.round_number, [reviewed], listed_review.first_place
        )
        if job.handed_back is None:
            # Meets FR-63.
            add_entry(
                context.review_list,
                review_entry(
                    listed_review.round_number,
                    DECISION_REVIEWER,
                    reviewed.result,
                    findings,
                ),
            )
            context.jobs.finished(kind, {"result": as_json(reviewed.result)})
            await remove_job_copy(
                review_context.copies, context.role_users.decision_reviewer
            )
        checked = await check_facts(
            context, listed_review.round_number, review_context, findings
        )
    kept.findings.extend(checked.findings)
    kept.dropped.update(checked.dropped)
    return checked.counted()
