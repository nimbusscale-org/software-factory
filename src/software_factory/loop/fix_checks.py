"""How a run has the fix validator check the implementer's answers to its last
round's important findings, and gives the implementer back what it didn't accept."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import ReviewDiff, remove_job_copy
from software_factory.git.working_copy import reading_repo
from software_factory.loop.copies import fix_check_copies
from software_factory.loop.fix_validation import (
    apply_fix_validation,
    run_fix_validator,
)
from software_factory.loop.job_list import as_json, from_json
from software_factory.loop.messages import FindingAnswers, given_back_message
from software_factory.loop.review_list import add_entry, fix_check_entry
from software_factory.loop.reviewers import ResumedJobs, ReviewContext
from software_factory.loop.run_context import (
    ImplementerSession,
    checked,
    implementer_job,
    session_to_carry_on,
    task_issue,
)
from software_factory.roles.fix_validator import FIX_VALIDATOR, FixValidatorResult

if TYPE_CHECKING:
    from software_factory.git.command import CommitId
    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.fix_validation import FixValidated
    from software_factory.loop.run_context import Kept, RunContext
    from software_factory.roles.implementer import ImplementerResult
    from software_factory.roles.run import RoleOutcome


@dataclass(frozen=True)
class AnsweredRound:
    """A round whose findings the implementer answered."""

    round_number: int
    # The work the round reviewed, which the answer starts from.
    reviewed: CommitId
    important: list[NumberedFinding]


async def validate_fixes(
    context: RunContext,
    session: ImplementerSession,
    kept: Kept,
    answered: AnsweredRound,
) -> RoleOutcome[ImplementerResult]:
    """Meets FR-440-1, FR-440-4 and FR-440-5. Hands back the implementer's last
    outcome."""
    important = answered.important
    first = await fix_check(
        context,
        kept,
        FixCheck(
            answered.round_number,
            1,
            important,
            answered.reviewed,
            FindingAnswers(declined=kept.decline_reasons(important)),
        ),
    )
    outcome = session.outcome
    if not first.rejected:
        return outcome
    given_back = [n for n in first.findings if n.finding_id in first.rejected]
    earlier = FindingAnswers(
        declined=kept.decline_reasons(given_back), earlier_reasons=first.rejected
    )
    kept.give(given_back)
    answer_start = kept.work_end
    outcome, made = await implementer_job(
        context,
        kept,
        ImplementerSession(session.role, outcome),
        given_back_message(given_back, earlier),
    )
    # An answer that changes no file, such as one that declines each finding, passed
    # the check step already.
    if made is not None:
        outcome = await checked(context, session.role, outcome, kept)
    second = await fix_check(
        context,
        kept,
        FixCheck(
            answered.round_number,
            2,
            given_back,
            answer_start,
            FindingAnswers(
                declined=kept.decline_reasons(given_back),
                earlier_reasons=first.rejected,
            ),
        ),
    )
    kept.update(
        [
            to_check_after_fix_check(n, second.rejected[n.finding_id])
            if n.finding_id in second.rejected
            else n
            for n in second.findings
        ]
    )
    return outcome


@dataclass(frozen=True)
class FixCheck:
    """One check of the fix validator on the implementer's `answers` to `findings`."""

    round_number: int
    # Its place among the fix validator's checks of the round's answers, from 1.
    check_number: int
    findings: list[NumberedFinding]
    # The commit the answer starts from.
    start: CommitId
    answers: FindingAnswers


async def fix_check(context: RunContext, kept: Kept, check: FixCheck) -> FixValidated:
    """Runs the check on the answer, which ends at `kept.work_end`, and keeps it in the
    run folder and in `kept`. A check whose finish a
    resumed run's job list holds hands back its record."""
    job = context.jobs.next_job("fix_validator")
    if job.handed_back is not None:
        result = from_json(FixValidatorResult, job.handed_back.get("result"))
        validated = apply_fix_validation(check.findings, result)
        kept.update(validated.findings)
        return validated
    session = session_to_carry_on(context.runner, job)
    sessions = {} if session is None else {FIX_VALIDATOR: session}
    if session is not None:
        context.jobs.carried_on("fix_validator")
    diff = ReviewDiff(check.start, kept.work_end)
    async with reading_repo(context.working_copy) as repo:
        review_context = ReviewContext(
            context.runner,
            repo,
            diff,
            context.settings.turn_budgets,
            context.role_users,
            has_parent_issue=context.issue.parent is not None,
            copies=fix_check_copies(
                context.copies, check.round_number, check.check_number
            ),
            resumed=ResumedJobs(sessions=sessions),
        )
        result = await run_fix_validator(
            review_context, task_issue(context), check.findings, check.answers
        )
    add_entry(
        context.review_list, fix_check_entry(check.round_number, result, check.findings)
    )
    context.jobs.finished("fix_validator", {"result": as_json(result)})
    await remove_job_copy(review_context.copies, context.role_users.fix_validator)
    validated = apply_fix_validation(check.findings, result)
    kept.update(validated.findings)
    return validated


def to_check_after_fix_check(numbered: NumberedFinding, reason: str) -> NumberedFinding:
    """Meets FR-440-6."""
    finding = numbered.finding
    problem = (
        f"{finding.problem}\n\nThe fix validator didn't accept the implementer's"
        " answer to it, even after it gave the finding back to the implementer once."
        f"\n\nWhat to check: {reason}"
    )
    return replace(numbered, finding=replace(finding, mark="to_check", problem=problem))
