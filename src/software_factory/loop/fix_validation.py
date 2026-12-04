from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.github.review_findings import FixVerdict

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.github.review_findings import NumberedFinding
    from software_factory.roles.fix_validator import FixValidatorResult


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
