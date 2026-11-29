"""Turns each reviewer's result into the findings the workflow works with."""

from typing import TYPE_CHECKING

from software_factory.github.pull_request import ReviewerFinding
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from software_factory.roles.quality_reviewer import QualityReviewerResult


def quality_reviewer_findings(result: QualityReviewerResult) -> list[ReviewerFinding]:
    return [
        ReviewerFinding(
            reviewer=QUALITY_REVIEWER,
            file=finding.file,
            line=finding.line,
            label=finding.label,
            mark=finding.mark,
            problem=finding.problem,
            details=(
                ("Where it goes wrong", finding.failure_case),
                ("Why this label", finding.label_reason),
            ),
            in_result=f"/findings/{place}",
        )
        for place, finding in enumerate(result.findings)
    ]
