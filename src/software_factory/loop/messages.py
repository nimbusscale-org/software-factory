from typing import TYPE_CHECKING

from software_factory.github.pull_request import MARK_NAMES, where

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from software_factory.github.pull_request import NumberedFinding

FINDINGS_INTRO = (
    "The reviewers reviewed your change. Here are their findings. Fix each one,"
    " or decline it with a reason."
)


def findings_message(given: Sequence[NumberedFinding]) -> str:
    """The message that gives the implementer a round's findings (FR-9).

    It names no reviewer, neither in its opening line nor on a finding. The
    implementer answers each finding the same way whichever reviewer it came from, so
    it has no need to know.
    """
    parts = [FINDINGS_INTRO]
    parts.extend(finding_text(numbered, mark="") for numbered in given)
    return "\n\n".join(parts) + "\n"


def reviewer_message(
    issue_body: str | None,
    earlier: Sequence[NumberedFinding],
    declined_ids: Collection[str],
    given_ids: Collection[str],
) -> str:
    """The message that starts a reviewer (TR-21, TR-26).

    `issue_body` is None when the work has no issue, such as a PR that closes no
    issue. `earlier` holds the reviewer's own findings from the run's earlier rounds.
    `given_ids` holds the IDs of the ones the workflow gave the implementer, and
    `declined_ids` the IDs of the ones the implementer declined.
    """
    earlier_text = (
        "\n\n".join(
            finding_text(n, earlier_mark(n.finding_id, declined_ids, given_ids))
            for n in earlier
        )
        if earlier
        else "None."
    )
    issue_text = "The change has no task issue."
    if issue_body is not None:
        # Tags, not headings, since the issue's body has headings of its own.
        issue_text = (
            "The body of the change's task issue:\n\n"
            f"<issue>\n{issue_body.strip()}\n</issue>"
        )
    return (
        f"{issue_text}\n\n"
        "The findings from earlier rounds:\n\n"
        f"<earlier_findings>\n{earlier_text}\n</earlier_findings>\n"
    )


def earlier_mark(
    finding_id: str, declined_ids: Collection[str], given_ids: Collection[str]
) -> str:
    """What the heading of an earlier finding adds after the finding's mark."""
    if finding_id in declined_ids:
        # The implementer's reason stays out (TR-10).
        return ", declined by the implementer"
    if finding_id not in given_ids:
        # Meets TR-20.
        return ", not given to the implementer"
    return ""


def finding_text(numbered: NumberedFinding, mark: str) -> str:
    finding = numbered.finding
    parts = [
        f"### {numbered.finding_id}, {with_article(MARK_NAMES[finding.mark])}{mark}",
        f"{where(finding)}, labeled {finding.label}.",
        f"**Problem:** {finding.problem}",
    ]
    parts.extend(f"**{heading}:** {text}" for heading, text in finding.details)
    return "\n\n".join(parts)


def with_article(name: str) -> str:
    return f"{'an' if name[0] in 'aeiou' else 'a'} {name}"
