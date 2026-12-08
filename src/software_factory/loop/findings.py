"""Turns each reviewer's result into the findings the workflow works with."""

from typing import TYPE_CHECKING

from software_factory.github.review_findings import ReviewerFinding
from software_factory.roles.decision_reviewer import DECISION_REVIEWER
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from software_factory.roles.decision_reviewer import DecisionReviewerResult
    from software_factory.roles.doc_reviewer import DocReviewerResult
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


def decision_reviewer_findings(
    result: DecisionReviewerResult,
) -> list[ReviewerFinding]:
    return [
        ReviewerFinding(
            reviewer=DECISION_REVIEWER,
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


def doc_reviewer_findings(result: DocReviewerResult) -> list[ReviewerFinding]:
    # This order is the order of the doc reviewer's finding IDs in a round.
    findings = [
        ReviewerFinding(
            reviewer=DOC_REVIEWER,
            file=finding.file,
            line=finding.line,
            label=finding.label,
            mark=finding.mark,
            problem=finding.problem,
            # The rewrite and its reason go back to whoever made the change, as the
            # doc standards' review checks say.
            details=(
                ("Where it goes wrong", finding.failure_case),
                ("Why this label", finding.label_reason),
                ("Suggested rewrite", finding.rewrite),
                ("Why the rewrite fixes it", finding.rewrite_reason),
            ),
            in_result=f"/findings/{place}",
        )
        for place, finding in enumerate(result.findings)
    ]
    findings.extend(
        ReviewerFinding(
            reviewer=DOC_REVIEWER,
            file=mismatch.file,
            line=mismatch.line,
            label=mismatch.label,
            mark=mismatch.mark,
            problem=(
                "The comment and the code it explains disagree."
                f"\n\nThe comment says: {mismatch.comment_says}"
                f"\n\nThe code does: {mismatch.code_does}"
            ),
            details=(("Why this label", mismatch.label_reason),),
            in_result=f"/mismatches/{place}",
        )
        for place, mismatch in enumerate(result.mismatches)
    )
    findings.extend(
        ReviewerFinding(
            reviewer=DOC_REVIEWER,
            file=item.file,
            line=item.line,
            label=item.label,
            mark=item.mark,
            problem=f"{item.problem}\n\nWhat to check: {item.what_to_check}",
            details=(),
            in_result=f"/to_check/{place}",
        )
        for place, item in enumerate(result.to_check)
    )
    findings.extend(
        ReviewerFinding(
            reviewer=DOC_REVIEWER,
            file=question.file,
            line=question.line,
            label=question.label,
            mark=question.mark,
            problem=(
                f"Nothing in the issue or the docs settles this: {question.unclear}"
                f"\n\nThe text it's about: {question.source_text}"
                f"\n\nThe suggested answer: {question.suggested_answer}"
            ),
            details=(),
            in_result=f"/questions/{place}",
        )
        for place, question in enumerate(result.questions)
    )
    return findings
