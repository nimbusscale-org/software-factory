"""How a run has the decision reviewer review the disagreements and decisions the
implementer lists, and the protected files the work changes, and keeps its findings."""

from typing import TYPE_CHECKING

from software_factory.git.review_copy import remove_job_copy
from software_factory.git.working_copy import reading_repo
from software_factory.loop.copies import decision_review_copies
from software_factory.loop.decision_review import (
    decision_review_of,
    run_decision_reviewer,
)
from software_factory.loop.job_list import ROLE_JOB_KINDS, as_json, from_json
from software_factory.loop.review_list import add_entry, review_entry
from software_factory.loop.reviewers import ResumedJobs, ReviewContext
from software_factory.loop.run_context import session_to_carry_on
from software_factory.loop.run_findings import (
    ROUND_NUMBER,
    check_facts,
    numbered,
    reviewed_work,
)
from software_factory.roles.decision_reviewer import (
    DECISION_REVIEWER,
    DecisionReviewerResult,
)

if TYPE_CHECKING:
    from software_factory.git.review_copy import ReviewDiff
    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.kept import Kept
    from software_factory.loop.run_context import RunContext


async def review_listed(
    context: RunContext, kept: Kept, diff: ReviewDiff, listed: str
) -> list[NumberedFinding]:
    """Runs the decision reviewer on `diff` and the disagreements, the decisions and
    the changed protected files in `listed`, then the fact checker when one of its
    findings needs it. Keeps its findings, numbered after each finding `kept` holds,
    and hands back its important ones.

    A resumed run whose job list holds the review's finish uses it in place of the
    review (TD-381-6).
    """
    first_place = len(kept.findings) + 1
    kind = ROLE_JOB_KINDS[DECISION_REVIEWER]
    job = context.jobs.next_job(kind)
    resumed = ResumedJobs()
    if job.handed_back is not None:
        recorded = from_json(DecisionReviewerResult, job.handed_back.get("result"))
        resumed = ResumedJobs(
            finished={DECISION_REVIEWER: decision_review_of(recorded)}
        )
    elif (session := session_to_carry_on(context.runner, job)) is not None:
        context.jobs.carried_on(kind)
        resumed = ResumedJobs(sessions={DECISION_REVIEWER: session})
    async with reading_repo(context.working_copy) as repo:
        review_context = ReviewContext(
            context.runner,
            repo,
            diff,
            context.settings.turn_budgets,
            context.role_users,
            has_parent_issue=context.issue.parent is not None,
            copies=decision_review_copies(context.copies),
            resumed=resumed,
            progress=context.progress,
        )
        review = await run_decision_reviewer(
            review_context, reviewed_work(context), listed, context.issue_tool
        )
        # Meets TD-601-1.
        findings = numbered(ROUND_NUMBER, [review], first_place)
        if job.handed_back is None:
            # Meets FR-63.
            add_entry(
                context.review_list,
                review_entry(ROUND_NUMBER, review.reviewer, review.result, findings),
            )
            context.jobs.finished(kind, {"result": as_json(review.result)})
            await remove_job_copy(
                review_context.copies, context.role_users.decision_reviewer
            )
        checked = await check_facts(context, ROUND_NUMBER, review_context, findings)
    kept.findings.extend(checked.findings)
    kept.dropped.update(checked.dropped)
    # Meets FR-590-11.
    return [n for n in checked.counted() if n.finding.mark == "important"]
