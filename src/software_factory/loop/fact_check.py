"""What the workflow does with the fact checker's result on a round's findings."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.github.review_findings import FactCheck

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.github.review_findings import NumberedFinding
    from software_factory.roles.fact_checker import FactCheckerResult


@dataclass(frozen=True)
class CheckedFindings:
    # The round's findings, in their order, each one the fact checker marked with its
    # label and mark. None of the dropped ones is here.
    findings: list[NumberedFinding]
    # Each finding the fact checker made a dropped candidate, with its label, and
    # with the mark its review gave it.
    dropped: list[NumberedFinding]


def apply_fact_check(
    findings: Sequence[NumberedFinding], result: FactCheckerResult
) -> CheckedFindings:
    """Meets FR-113. `result` is one whose finding IDs fit the findings the fact
    checker was given.
    """
    settled = {s.finding_id: s for s in result.settled}
    kept: list[NumberedFinding] = []
    dropped: list[NumberedFinding] = []
    for numbered in findings:
        check = settled.get(numbered.finding_id)
        if check is None:
            kept.append(numbered)
            continue
        finding = replace(
            numbered.finding,
            label=check.label,
            fact_check=FactCheck(
                reviewer_label=numbered.finding.label,
                label_reason=check.label_reason,
                evidence=check.evidence,
            ),
        )
        if check.mark == "dropped":
            dropped.append(replace(numbered, finding=finding))
        else:
            kept.append(replace(numbered, finding=replace(finding, mark=check.mark)))
    return CheckedFindings(findings=kept, dropped=dropped)
