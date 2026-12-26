from typing import TYPE_CHECKING

from software_factory.github.finding_lists import NONE, findings_comment, indent
from software_factory.github.listed_calls import quote
from software_factory.github.review_findings import where

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.github.pull_request import PullRequestUpdate, RunRecord
    from software_factory.github.review_findings import (
        FixRequestFinding,
        FixVerdict,
        NumberedFinding,
    )
    from software_factory.roles.agent_list import AgentListEntry


def review_comment(record: RunRecord) -> str:
    """The comment on the run's PR (FR-89). It opens with the reviewers (FR-90)."""
    return (
        f"The factory's reviewers, {record.reviewers}, reviewed the run's work.\n\n"
        + findings_comment(record.findings, record.given)
        + fix_verdicts_comment(record.findings)
        + acceptance_comment(record.put_back_acceptance_files)
        + turn_budget_comment(record.starts)
        + context_budget_comment(record.starts)
    )


def fix_request_comment(update: PullRequestUpdate) -> str:
    """The new comment on the run's PR for a continuation (FR-744-5, FR-744-14)."""
    fix_request = update.fix_request
    answer = [update.how_fixed] if update.how_fixed.strip() else []
    if update.decline_reason is not None:
        answer.append(f"Declined because: {update.decline_reason}")
    verdict = fix_request.fix_verdict
    sections = {
        "The fix request": quoted_fix_request(fix_request),
        "The implementer's answer": "\n\n".join(answer) or NONE,
        "The fix validator's last verdict": (
            NONE if verdict is None else verdict_text(verdict)
        ),
    }
    return (
        "The factory continued its run to answer the fix request"
        f" `{fix_request.finding_id}`, and put the result on this PR.\n\n"
        + "\n\n".join(f"## {heading}\n\n{text}" for heading, text in sections.items())
        + "\n"
        + acceptance_comment(update.put_back_acceptance_files)
        + turn_budget_comment(update.starts)
    )


def quoted_fix_request(fix_request: FixRequestFinding) -> str:
    """The fix request's text, quoted. The text of each one it takes in comes first."""
    quoted = [quote(text) for text in fix_request.texts]
    if len(quoted) > 1:
        quoted.append(
            "  The last of these fix requests is the latest one, and decides where two"
            " disagree."
        )
    return "\n\n".join(quoted)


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


def acceptance_comment(put_back: Sequence[str] | None) -> str:
    """Meets FR-597-3. Empty when `put_back` is None, for a run with no acceptance test
    files."""
    if put_back is None:
        return ""
    heading = (
        "Acceptance test files the implementer changed, which the workflow put back"
    )
    lines = [f"- `{file}`" for file in put_back]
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


def context_budget_comment(starts: Sequence[AgentListEntry]) -> str:
    """Meets FR-806-1."""
    lines = [
        f"- The {start.agent}, started: {start.context_used:,} tokens of context, past"
        f" the context budget of {start.context_budget:,}."
        for start in starts
        if start.past_context_budget()
    ]
    heading = "Implementer's first start that used more context than the context budget"
    return f"\n## {heading}\n\n" + ("\n".join(lines) if lines else NONE) + "\n"
