"""The admission phase's checks of the run's issue against the factory's rules for
issues."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.github.api import GitHubError
from software_factory.github.issue import Issue, read_issue

if TYPE_CHECKING:
    from collections.abc import Mapping

    from software_factory.github.api import GraphQL, Repo

# Each issue type a run takes (FR-428-2), with the headings of the sections its body
# has (FR-428-4).
SECTIONS: Mapping[str, tuple[str, ...]] = {
    "Task": ("## Why", "## Design", "## Do", "## Acceptance criteria"),
    "Bug": (
        "## What happened",
        "## Expected",
        "## Design",
        "## Do",
        "## Acceptance criteria",
    ),
}


@dataclass(frozen=True)
class CheckedIssue:
    """The run's issue, and the reason from each check of it that refuses the run."""

    # None when the issue couldn't be read.
    issue: Issue | None
    reasons: list[str]


async def check_issue(graphql: GraphQL, repo: Repo, number: int) -> CheckedIssue:
    try:
        issue = await read_issue(graphql, repo, number)
    except GitHubError as error:
        reason = (
            f"The issue couldn't be read, so the factory couldn't check it. {error}"
        )
        return CheckedIssue(None, [reason])
    return CheckedIssue(issue, issue_rule_reasons(issue))


def issue_rule_reasons(issue: Issue) -> list[str]:
    """The reason from each check of the issue that refuses the run."""
    reasons = []
    issue_type = None if issue.issue_type is None else issue.issue_type.name
    sections = None if issue_type is None else SECTIONS.get(issue_type)
    if sections is None:
        has = "no issue type" if issue_type is None else f"the issue type {issue_type}"
        reasons.append(
            f"The issue has {has}. The factory runs only on an issue whose issue type"
            f" is {' or '.join(SECTIONS)}."
        )
    else:
        lines = {line.rstrip() for line in issue.body.splitlines()}
        missing = [heading for heading in sections if heading not in lines]
        if missing:
            reasons.append(
                f"The issue's body lacks sections that a {issue_type} issue's body has,"
                f" each under its heading: {', '.join(f'`{h}`' for h in missing)}."
            )
    # Meets FR-428-3.
    if issue.sub_issues.total_count:
        reasons.append(
            "The issue has a sub-issue, so it's a parent issue. The factory runs only"
            " on an issue with no sub-issue."
        )
    return reasons
