"""How a run numbers its reviews' findings, and has the fact checker check them."""

from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import remove_job_copy
from software_factory.github.review_findings import NumberedFinding
from software_factory.loop.fact_check import (
    FactChecked,
    apply_fact_check,
    findings_to_fact_check,
    run_fact_checker,
)
from software_factory.loop.job_list import as_json, from_json
from software_factory.loop.messages import ReviewedWork
from software_factory.loop.review_list import add_entry, check_entry
from software_factory.loop.reviewers import ResumedJobs
from software_factory.loop.run_context import session_to_carry_on, task_issue
from software_factory.roles.fact_checker import FACT_CHECKER, FactCheckerResult

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.loop.reviewers import Review, ReviewContext
    from software_factory.loop.run_context import RunContext

# Meets FR-458-1.
ROUND_NUMBER = 1


def numbered(
    round_number: int, reviews: Sequence[Review], first_place: int = 1
) -> list[NumberedFinding]:
    """Meets TD-601-1. The places follow the order of `reviews`, from `first_place`."""
    findings = [finding for review in reviews for finding in review.findings]
    return [
        NumberedFinding(finding_id=f"R{round_number}-{place}", finding=finding)
        for place, finding in enumerate(findings, start=first_place)
    ]


def reviewed_work(context: RunContext) -> ReviewedWork:
    taken = context.taken
    return ReviewedWork(task_issue(context), () if taken is None else taken.tests.files)


async def check_facts(
    context: RunContext,
    round_number: int,
    review_context: ReviewContext,
    findings: list[NumberedFinding],
) -> FactChecked:
    """Runs the fact checker on the findings that FR-601-1 has it check, when
    `findings` has any, and applies its result to `findings` (FR-113)."""
    given = findings_to_fact_check(findings)
    if not given:
        return FactChecked(findings, frozenset())
    job = context.jobs.next_job("fact_checker")
    if job.handed_back is not None:
        result = from_json(FactCheckerResult, job.handed_back.get("result"))
        return apply_fact_check(findings, result)
    session = session_to_carry_on(context.runner, job)
    sessions = {} if session is None else {FACT_CHECKER: session}
    if session is not None:
        context.jobs.carried_on("fact_checker")
    result = await run_fact_checker(
        replace(review_context, resumed=ResumedJobs(sessions=sessions)),
        reviewed_work(context),
        given,
        context.issue_tool,
    )
    # Meets FR-63.
    add_entry(context.review_list, check_entry(round_number, result, given))
    context.jobs.finished("fact_checker", {"result": as_json(result)})
    await remove_job_copy(review_context.copies, context.role_users.fact_checker)
    return apply_fact_check(findings, result)
