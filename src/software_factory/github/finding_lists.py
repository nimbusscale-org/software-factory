"""The lists of findings in the comments the factory posts on a PR."""

from typing import TYPE_CHECKING

from software_factory.github.review_findings import (
    MARK_NAMES,
    not_given,
    to_check,
    where,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from software_factory.github.review_findings import NumberedFinding

NONE = "None."


def findings_comment(
    findings: Sequence[NumberedFinding],
    given: Collection[str],
    author: str = "the implementer",
) -> str:
    """The lists of a comment on a PR. Says None. for a list that has nothing in it.

    `given` holds the IDs of the findings that `author` got. Meets FR-25, FR-30, FR-62
    and FR-121.
    """
    not_given_lines = [
        f"- **{n.finding_id}**, a {MARK_NAMES[n.finding.mark]} from the"
        f" {n.finding.reviewer}, {where(n.finding)}: {indent(n.finding.problem)}"
        for n in not_given(findings, given)
    ]
    sections = {
        f"Nits and pre-existing findings {author} didn't get": not_given_lines,
        "Findings to check": to_check_lines(findings),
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
        f" {indent(n.finding.problem)}"
        for n in to_check(findings)
    ]


def indent(text: str) -> str:
    """Indents each line after the first, so a blank line doesn't end the item."""
    return text.replace("\n", "\n  ")
