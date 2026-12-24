"""How the workflow runs the fix validator on the implementer's answers to findings, or
to a fix request, and what it does with the fix validator's result."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import same_files
from software_factory.github.review_findings import FixRequestFinding, FixVerdict
from software_factory.loop.answer_messages import fix_validator_message
from software_factory.loop.contract import TargetFolder, make
from software_factory.loop.progress import counted, role_job
from software_factory.loop.reviewers import job_copy
from software_factory.roles.fix_validator import FIX_VALIDATOR, fix_validator

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.github.review_findings import AnsweredFinding
    from software_factory.loop.answer_messages import FindingAnswers
    from software_factory.loop.messages import TaskIssue
    from software_factory.loop.reviewers import ReviewContext
    from software_factory.roles.fix_validator import FixValidatorResult


async def run_fix_validator(
    review_context: ReviewContext,
    issue: TaskIssue,
    findings: Sequence[AnsweredFinding],
    answers: FindingAnswers,
) -> FixValidatorResult:
    """Runs the fix validator on the implementer's `answers` to `findings`, in a
    validation copy of its own, and hands back its result.

    `review_context.diff` is the changes the fix validator gets.
    """
    user = review_context.role_users.fix_validator
    diff = review_context.diff
    message = fix_validator_message(
        issue,
        findings,
        answers,
        changed_no_file=await same_files(review_context.repo, diff),
    )
    session = review_context.resumed.sessions.get(FIX_VALIDATOR)
    with role_job(review_context.progress, FIX_VALIDATOR) as end:
        async with job_copy(review_context, user, session) as path:
            # Meets TR-526-1 and FR-645-1.
            await make(
                "setup", TargetFolder(path, "the fix validator's validation copy", user)
            )
            definition = replace(
                fix_validator([n.finding_id for n in findings]),
                turn_budget=review_context.turn_budgets.fix_validator,
            )
            runner = review_context.runner
            if session is None:
                # Each check starts in a new session (TR-439-4).
                outcome = await runner.start(definition, message, path, user)
            else:
                # The check goes on in the session it started in, so it's still the
                # check's own session (TR-439-4).
                outcome = await runner.carry_on(
                    definition, message, path, user, session
                )
        accepted = sum(verdict.accepted for verdict in outcome.result.verdicts)
        end(f"{accepted} of {counted(len(findings), 'answer')} accepted.")
    return outcome.result


@dataclass(frozen=True)
class FixValidated:
    """The findings the fix validator was given, after its check."""

    # In their order, each one with the fix validator's verdict on its answer.
    findings: list[AnsweredFinding]
    # The ID of each finding whose answer it didn't accept, in the findings' order,
    # with what's still wrong.
    rejected: dict[str, str]


def apply_fix_validation(
    findings: Sequence[AnsweredFinding], result: FixValidatorResult
) -> FixValidated:
    """`findings` are the ones the fix validator was given, and `result` is one with
    exactly one verdict for each of them."""
    verdicts = {v.finding_id: v for v in result.verdicts}
    checked: list[AnsweredFinding] = []
    rejected: dict[str, str] = {}
    for answered in findings:
        verdict = verdicts[answered.finding_id]
        checked.append(
            with_verdict(
                answered, FixVerdict(accepted=verdict.accepted, reason=verdict.reason)
            )
        )
        if not verdict.accepted:
            rejected[answered.finding_id] = verdict.reason
    return FixValidated(checked, rejected)


def with_verdict(answered: AnsweredFinding, verdict: FixVerdict) -> AnsweredFinding:
    if isinstance(answered, FixRequestFinding):
        return replace(answered, fix_verdict=verdict)
    return replace(answered, finding=replace(answered.finding, fix_verdict=verdict))
