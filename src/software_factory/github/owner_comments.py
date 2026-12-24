"""The comments a run posts on its issue when its PR leaves something for the owner."""

from typing import TYPE_CHECKING

from software_factory.github.finding_lists import indent, to_check_lines
from software_factory.github.listed_calls import (
    MISSING_REASONS,
    UNMET_CRITERIA,
    missing_reason_lines,
    unmet_criterion_lines,
)
from software_factory.github.pull_request_comment import quoted_fix_request

if TYPE_CHECKING:
    from software_factory.github.pull_request import PullRequest, RunRecord
    from software_factory.github.review_findings import FixRequestFinding


def waits_on_owner(record: RunRecord, pull_request: PullRequest) -> str:
    """The comment on the issue whose PR has a finding to check. Meets FR-76 and
    FR-121."""
    return (
        f"The factory's run on this issue {pull_request.run_did},"
        f" {pull_request.url}. The PR waits on the owner because of"
        " these findings to check.\n\n"
        + "\n".join(
            [
                *to_check_lines(record.findings),
                *map(fix_request_line, record.fix_requests_to_check),
            ]
        )
        + "\n"
    )


def fix_request_line(fix_request: FixRequestFinding) -> str:
    verdict = fix_request.fix_verdict
    to_check = (
        "" if verdict is None else f"\n\n  What to check: {indent(verdict.reason)}"
    )
    return (
        f"- **{fix_request.finding_id}**, a fix request whose answer the fix validator"
        f" didn't accept:\n\n{quoted_fix_request(fix_request)}{to_check}"
    )


def left_for_owner(record: RunRecord, pull_request: PullRequest) -> str:
    """Meets FR-590-5."""
    sections = {
        MISSING_REASONS: missing_reason_lines(record.last_result),
        UNMET_CRITERIA: unmet_criterion_lines(record.last_result),
    }
    return (
        f"The factory's run on this issue {pull_request.run_did},"
        f" {pull_request.url}. The PR is part of this issue, and leaves"
        " these for the owner.\n\n"
        + "\n\n".join(
            f"## {heading}\n\n" + "\n".join(lines)
            for heading, lines in sections.items()
            if lines
        )
        + "\n"
    )
