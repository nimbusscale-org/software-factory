"""The lists of the implementer's disagreements and decisions, and of the protected
files the work changes, in a run's PR description."""

from typing import TYPE_CHECKING

from software_factory.github.finding_lists import indent

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.loop.protected_files import ChangedProtectedFile
    from software_factory.roles.implementer import Decision, DocCodeDisagreement

DISAGREEMENTS = "Doc and code disagreements"
DECISIONS = "Decisions on open points"
PROTECTED_FILES = "Changes to protected files"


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


def quote(text: str) -> str:
    """The text as a quote inside a list item, with every line quoted."""
    return "\n".join(f"  > {line}".rstrip() for line in text.splitlines())
