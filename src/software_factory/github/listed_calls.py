"""The lists in the description of a run's PR."""

from typing import TYPE_CHECKING

from software_factory.github.finding_lists import indent
from software_factory.github.review_findings import where

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.github.pull_request import RunRecord
    from software_factory.loop.protected_files import ChangedProtectedFile
    from software_factory.roles.implementer import (
        Decision,
        DocCodeDisagreement,
        ImplementerResult,
    )

DISAGREEMENTS = "Doc and code disagreements"
DECISIONS = "Decisions on open points"
PROTECTED_FILES = "Changes to protected files"
MISSING_REASONS = "Missing reasons"
UNMET_CRITERIA = "Acceptance criteria the implementer couldn't meet or show it met"
WRONG_ACCEPTANCE_TESTS = "Acceptance tests the implementer thinks are wrong"


def declined_lines(record: RunRecord) -> list[str]:
    """Meets FR-18."""
    findings = {n.finding_id: n.finding for n in record.findings}
    lines = []
    for declined in record.declined:
        finding = findings.get(declined.finding_id)
        about = (
            "no review reported a finding with this ID."
            if finding is None
            else f"{where(finding)}: {indent(finding.problem)}"
        )
        lines.append(
            f"- **{declined.finding_id}**, {about}\n\n"
            f"  Declined because: {indent(declined.reason)}"
        )
    return lines


def disagreement_lines(disagreements: Sequence[DocCodeDisagreement]) -> list[str]:
    """Meets FR-19."""
    return [
        f"- **{d.item_id}**, in {indent(d.code)}: {indent(d.disagreement)}"
        for d in disagreements
    ]


def decision_lines(decisions: Sequence[Decision]) -> list[str]:
    """Meets FR-20."""
    return [
        f"- On this text:\n\n{quote(d.text)}\n\n"
        f"  It left unclear: {indent(d.unclear)}\n\n"
        f"  The implementer chose: {indent(d.decision)}"
        for d in decisions
    ]


def protected_file_lines(changed: Sequence[ChangedProtectedFile]) -> list[str]:
    """Meets FR-647-3 and TD-664-1."""
    return [
        f"- `{change.file}`: {indent(reason_given(change.reason))}"
        for change in changed
    ]


def reason_given(reason: str | None) -> str:
    if reason is None:
        return "The implementer's last result gives no reason."
    return reason


def missing_reason_lines(result: ImplementerResult) -> list[str]:
    """Meets FR-21."""
    return [
        f"- What's the reason for this decision?\n\n{quote(m.decision)}\n\n"
        f"  {indent(suggestion(m.suggested_reason))}"
        for m in result.missing_reasons
    ]


def unmet_criterion_lines(result: ImplementerResult) -> list[str]:
    """Meets FR-590-2."""
    return [
        f"- On this criterion:\n\n{quote(u.criterion)}\n\n  Why: {indent(u.reason)}"
        for u in result.unmet_criteria
    ]


def wrong_acceptance_test_lines(result: ImplementerResult) -> list[str]:
    """Meets FR-74."""
    return [
        f"- `{w.test}`, in `{w.file}`: {indent(w.reason)}"
        for w in result.wrong_acceptance_tests
    ]


def suggestion(suggested_reason: str | None) -> str:
    if suggested_reason is None:
        return "The implementer has no reason to suggest."
    return f"The implementer suggests: {suggested_reason}"


def quote(text: str) -> str:
    """The text as a quote inside a list item, with every line quoted."""
    return "\n".join(f"  > {line}".rstrip() for line in text.splitlines())
