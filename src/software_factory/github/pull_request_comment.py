from typing import TYPE_CHECKING

from software_factory.github.finding_lists import NONE, findings_comment, indent
from software_factory.github.review_findings import where

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.github.pull_request import RunRecord
    from software_factory.github.review_findings import FixVerdict, NumberedFinding
    from software_factory.roles.agent_list import AgentListEntry


def review_comment(record: RunRecord) -> str:
    """The comment on the run's PR (FR-89). It opens with the reviewers (FR-90)."""
    return (
        f"The factory's reviewers, {record.reviewers}, reviewed the run's work.\n\n"
        + findings_comment(record.findings, record.given)
        + fix_verdicts_comment(record.findings)
        + acceptance_comment(record)
        + turn_budget_comment(record.starts)
    )


def fix_verdicts_comment(findings: Sequence[NumberedFinding]) -> str:
    """Meets FR-448-1 and FR-62."""
    lines = [
        f"- **{n.finding_id}**, from the {n.finding.reviewer}, {where(n.finding)}:"
        f" {indent(n.finding.problem)}\n\n"
        f"  {verdict_text(n.finding.fix_verdict)}"
        for n in findings
        if n.finding.mark == "important" and n.finding.fix_verdict is not None
    ]
    heading = "The fix validator's verdicts"
    return f"\n## {heading}\n\n" + ("\n".join(lines) if lines else NONE) + "\n"


def verdict_text(verdict: FixVerdict) -> str:
    said = "Accepted" if verdict.accepted else "Not accepted"
    return f"{said}: {indent(verdict.reason)}"


def acceptance_comment(record: RunRecord) -> str:
    """Meets FR-597-3. Empty when the run has no acceptance test files."""
    if record.put_back_acceptance_files is None:
        return ""
    heading = (
        "Acceptance test files the implementer changed, which the workflow put back"
    )
    lines = [f"- `{file}`" for file in record.put_back_acceptance_files]
    return f"\n## {heading}\n\n" + ("\n".join(lines) if lines else NONE) + "\n"


def turn_budget_comment(starts: Sequence[AgentListEntry]) -> str:
    """Meets FR-528-3."""
    lines = [
        f"- The {start.agent}, {'resumed' if start.resumed else 'started'}:"
        f" {start.replies} turns, past its turn budget of {start.turn_budget}."
        for start in starts
        if start.past_turn_budget()
    ]
    heading = "Agents that took more turns than their turn budget"
    return f"\n## {heading}\n\n" + ("\n".join(lines) if lines else NONE) + "\n"
