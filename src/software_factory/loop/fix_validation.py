"""How the workflow runs the fix validator on the implementer's answers to findings,
and what it does with the fix validator's result."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import review_copy, same_files
from software_factory.github.review_findings import FixVerdict
from software_factory.loop.contract import TargetFolder, make
from software_factory.loop.messages import fix_validator_message
from software_factory.roles.fix_validator import fix_validator
from software_factory.roles.run import NewSession

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.messages import FindingAnswers, TaskIssue
    from software_factory.loop.reviewers import ReviewContext
    from software_factory.roles.fix_validator import FixValidatorResult


async def run_fix_validator(
    review_context: ReviewContext,
    issue: TaskIssue,
    findings: Sequence[NumberedFinding],
    answers: FindingAnswers,
) -> FixValidatorResult:
    """Runs the fix validator on the implementer's `answers` to `findings`, in a
    validation copy of its own, and hands back its result.

    `review_context.diff` runs from the work the findings are about to the answer.
    """
    user = review_context.role_users.fix_validator
    diff = review_context.diff
    message = fix_validator_message(
        issue,
        findings,
        answers,
        changed_no_file=await same_files(review_context.repo, diff),
    )
    async with review_copy(review_context.repo, diff, user) as path:
        # Meets TR-439-2 and TR-439-3.
        await make(
            "setup", TargetFolder(path, "the fix validator's validation copy", user)
        )
        definition = replace(
            fix_validator([n.finding_id for n in findings]),
            turn_budget=review_context.turn_budgets.fix_validator,
        )
        session_id = review_context.job_list.start("fix_validator", path)
        # Started, never resumed, so each check is in a new session (TR-439-4).
        outcome = await review_context.runner.start_session(
            definition, message, NewSession(path, user, session_id)
        )
    return outcome.result


@dataclass(frozen=True)
class FixValidated:
    """The findings the fix validator was given, after its check."""

    # In their order, each one with the fix validator's verdict on its answer.
    findings: list[NumberedFinding]
    # The ID of each finding whose answer it didn't accept, in the findings' order,
    # with what's still wrong.
    rejected: dict[str, str]


def apply_fix_validation(
    findings: Sequence[NumberedFinding], result: FixValidatorResult
) -> FixValidated:
    """`findings` are the ones the fix validator was given, and `result` is one with
    exactly one verdict for each of them."""
    verdicts = {v.finding_id: v for v in result.verdicts}
    checked: list[NumberedFinding] = []
    rejected: dict[str, str] = {}
    for numbered in findings:
        verdict = verdicts[numbered.finding_id]
        finding = replace(
            numbered.finding,
            fix_verdict=FixVerdict(accepted=verdict.accepted, reason=verdict.reason),
        )
        checked.append(replace(numbered, finding=finding))
        if not verdict.accepted:
            rejected[numbered.finding_id] = verdict.reason
    return FixValidated(checked, rejected)
