from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

# Meets FR-596-1.
type Mark = Literal["important", "pre_existing", "nit", "to_check"]


@dataclass(frozen=True)
class FactCheck:
    """What the fact checker found out about a finding to check it settled (FR-111)."""

    # The label the finding's review gave it, before the fact checker's replaced it.
    reviewer_label: str
    label_reason: str
    evidence: str


@dataclass(frozen=True)
class FixVerdict:
    accepted: bool
    reason: str


@dataclass(frozen=True)
class ReviewerFinding:
    """A finding from any reviewer, in the one shape the workflow uses for them all.

    Each reviewer's result schema stays its own, so that no role has a field it
    doesn't fill in (CS-8).
    """

    # The reviewer the finding came from, which the PR's comment names (FR-62).
    reviewer: str
    file: str
    line: int
    # The label the fact checker gave, for a finding it marked (FR-113).
    label: str
    # The mark its reviewer gave, or the fact checker's for a finding it marked
    # (FR-113), and `to_check` for one that FR-440-6 or FR-590-12 makes a finding to
    # check.
    mark: Mark
    # What the PR's comment and its description give for the finding. For a finding
    # to check, it says what the owner checks (FR-30).
    problem: str
    # Each part after the problem, in order, as its heading and its text.
    details: tuple[tuple[str, str], ...]
    # Where the finding is in what the reviewer handed back, as a JSON Pointer, such
    # as `/findings/0`. The run folder's review list keeps it with the finding's ID.
    in_result: str
    # None until the fact checker settles the finding.
    fact_check: FactCheck | None = None
    # The fix validator's last verdict on the implementer's answer to the finding.
    # None until the fix validator checks it.
    fix_verdict: FixVerdict | None = None


@dataclass(frozen=True)
class NumberedFinding:
    finding_id: str
    finding: ReviewerFinding


@dataclass(frozen=True)
class FixRequestFinding:
    """A continuation's fix request, which the check of its answer takes as one
    important finding (FR-744-3)."""

    # The fix request's ID, such as `fix-request-1`.
    finding_id: str
    # What the implementer and the fix validator read, with the text of each fix request
    # it takes in (FR-744-22).
    text: str
    # As `ReviewerFinding.fix_verdict`.
    fix_verdict: FixVerdict | None = None


# What the implementer answers, and the fix validator checks the answer to.
type AnsweredFinding = NumberedFinding | FixRequestFinding


def not_given(
    findings: Sequence[NumberedFinding], given: Collection[str]
) -> list[NumberedFinding]:
    """Meets FR-25."""
    return [
        numbered
        for numbered in findings
        if numbered.finding.mark in {"nit", "pre_existing"}
        and numbered.finding_id not in given
    ]


def to_check(findings: Sequence[NumberedFinding]) -> list[NumberedFinding]:
    return [n for n in findings if n.finding.mark == "to_check"]


MARK_NAMES: dict[Mark, str] = {
    "important": "important finding",
    "pre_existing": "pre-existing finding",
    "nit": "nit",
    "to_check": "finding to check",
}


def where(finding: ReviewerFinding) -> str:
    return f"`{finding.file}:{finding.line}`"


def with_article(name: str) -> str:
    return f"{'an' if name[0] in 'aeiou' else 'a'} {name}"
