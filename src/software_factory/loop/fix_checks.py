"""How a run has the fix validator check the implementer's answers to its last
round's important findings, and gives the implementer back what it didn't accept."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from software_factory.git.review_copy import ReviewDiff
from software_factory.git.working_copy import reading_repo
from software_factory.loop.fix_validation import (
    apply_fix_validation,
    run_fix_validator,
)
from software_factory.loop.messages import FindingAnswers, given_back_message
from software_factory.loop.review_list import add_entry, fix_check_entry
from software_factory.loop.reviewers import ReviewContext
from software_factory.loop.run_context import (
    ImplementerCall,
    apply_implementer_job,
    checked,
    implementer_job,
    task_issue,
)
from software_factory.roles.fix_validator import FixValidatorResult

if TYPE_CHECKING:
    from software_factory.git.command import CommitId
    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.fix_validation import FixValidated
    from software_factory.loop.job_list import JobId
    from software_factory.loop.run_context import (
        ImplementerSession,
        Kept,
        RunContext,
    )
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
            important,
            answered.reviewed,
            kept.head,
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
    answer_start = kept.head
    call = ImplementerCall(
        session.role, given_back_message(given_back, earlier), outcome
    )
    job = await implementer_job(context, kept, call)
    outcome = apply_implementer_job(context, kept, job)
    # An answer that changes no file, such as one that declines each finding, passed
    # the check step already.
    if job.commit is not None:
        outcome = await checked(context, session.role, outcome, kept)
    second = await fix_check(
        context,
        kept,
        FixCheck(
            answered.round_number,
            given_back,
            answer_start,
            kept.head,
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
    findings: list[NumberedFinding]
    # The commits the answer starts from and ends at.
    start: CommitId
    end: CommitId
    answers: FindingAnswers


FIX_VALIDATOR_RESULT = TypeAdapter(FixValidatorResult)


async def fix_check(context: RunContext, kept: Kept, check: FixCheck) -> FixValidated:
    """Runs the check on the answer as a `fix_validator` job, and keeps it in the run
    folder and in `kept`."""

    async def job(job_id: JobId) -> FixValidatorResult:
        async with reading_repo(context.working_copy) as repo:
            review_context = ReviewContext(
                context.runner,
                repo,
                ReviewDiff(check.start, check.end),
                context.settings.turn_budgets,
                context.role_users,
                has_parent_issue=context.issue.parent is not None,
                jobs=context.jobs,
                job=job_id,
            )
            result = await run_fix_validator(
                review_context, task_issue(context), check.findings, check.answers
            )
        add_entry(
            context.review_list,
            fix_check_entry(check.round_number, result, check.findings),
        )
        return result

    result = await context.jobs.run("fix_validator", job, FIX_VALIDATOR_RESULT)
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
