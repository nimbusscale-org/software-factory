"""The lists of findings in the comments the factory posts on a PR."""

from typing import TYPE_CHECKING

from software_factory.github.review_findings import (
    MARK_NAMES,
    not_given,
    to_check,
    where,
    with_article,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from software_factory.github.review_findings import (
        NumberedFinding,
        ReviewerFinding,
    )

NONE = "None."


def findings_comment(
    findings: Sequence[NumberedFinding],
    given: Collection[str],
    fact_dropped: Sequence[NumberedFinding],
    author: str = "the implementer",
) -> str:
    """The lists of a comment on a PR. Says None. for a list that has nothing in it.

    `given` holds the IDs of the findings that `author` got, and `fact_dropped` each
    finding the fact checker made a dropped candidate. Meets FR-25, FR-30, FR-62,
    FR-115 and FR-118.
    """
    not_given_lines = [
        f"- **{n.finding_id}**, a {MARK_NAMES[n.finding.mark]} from the"
        f" {n.finding.reviewer}, {where(n.finding)}: {indent(n.finding.problem)}"
        + fact_check_evidence(n.finding)
        for n in not_given(findings, given)
    ]
    sections = {
        f"Nits and pre-existing findings {author} didn't get": not_given_lines,
        "Findings to check": to_check_lines(findings),
        "Findings the fact checker settled": fact_checked_lines(findings, fact_dropped),
    }
    return (
        "\n\n".join(
            f"## {heading}\n\n" + ("\n".join(lines) if lines else NONE)
            for heading, lines in sections.items()
        )
        + "\n"
    )


def to_check_lines(findings: Sequence[NumberedFinding]) -> list[str]:
    return [
        f"- **{n.finding_id}**, from the {n.finding.reviewer}, {where(n.finding)}:"
        f" {indent(n.finding.problem)}" + fact_check_evidence(n.finding)
        for n in to_check(findings)
    ]


def fact_checked_lines(
    findings: Sequence[NumberedFinding], fact_dropped: Sequence[NumberedFinding]
) -> list[str]:
    """Each finding the fact checker marked, then each one it made a dropped
    candidate, with the label it gave it (FR-115).
    """
    outcomes = [
        (n, check, with_article(MARK_NAMES[n.finding.mark]))
        for n in findings
        if (check := n.finding.fact_check) is not None
    ]
    outcomes.extend(
        (n, check, "a dropped candidate")
        for n in fact_dropped
        if (check := n.finding.fact_check) is not None
    )
    return [
        f"- **{numbered.finding_id}**, from the {numbered.finding.reviewer},"
        f" {where(numbered.finding)}, labeled {check.reviewer_label} by its review and"
        f" {numbered.finding.label} by the fact checker, which made it {outcome}:"
        f" {indent(numbered.finding.problem)}\n\n"
        f"  Why the fact checker's label fits: {indent(check.label_reason)}"
        + fact_check_evidence(numbered.finding)
        for numbered, check, outcome in outcomes
    ]


EVIDENCE_HEADING = "What the fact checker ran or read, and what that showed"


def fact_check_evidence(finding: ReviewerFinding) -> str:
    """The fact checker's evidence, as a paragraph of a list item, or empty when the
    fact checker didn't settle the finding (FR-118).
    """
    if finding.fact_check is None:
        return ""
    return f"\n\n  {EVIDENCE_HEADING}: {indent(finding.fact_check.evidence)}"


def indent(text: str) -> str:
    """Indents each line after the first, so a blank line doesn't end the item."""
    return text.replace("\n", "\n  ")
