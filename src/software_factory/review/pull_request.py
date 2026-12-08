from typing import TYPE_CHECKING

from software_factory.github.api import GraphQL, Reply, Repo, ask
from software_factory.github.listed_calls import DECISIONS

if TYPE_CHECKING:
    from pydantic import JsonValue

# Only the first closing issue, since `closing_issue` and `closes_sub_issue` use it
# only when `totalCount` is 1 (TR-26, FR-168).
READ_PULL_REQUEST = """
query ReadPullRequest($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      id number url baseRefName body
      closingIssuesReferences(first: 1) {
        totalCount nodes { number body parent { number } }
      }
    }
  }
}
"""


class ParentIssue(Reply):
    number: int


class ClosingIssue(Reply):
    number: int
    body: str
    parent: ParentIssue | None


class ClosingIssues(Reply):
    total_count: int
    nodes: list[ClosingIssue]


class PullRequestToReview(Reply):
    # GitHub's node ID, which the API's mutations take.
    id: str
    number: int
    url: str
    base_ref_name: str
    body: str
    closing_issues_references: ClosingIssues

    def listed_decisions(self) -> str:
        """The description's section under the heading `Decisions on open points`, as
        it is, or "" when the description has no such section (TR-590-2)."""
        lines = self.body.splitlines()
        heading = f"## {DECISIONS}"
        try:
            start = next(i for i, line in enumerate(lines) if line.strip() == heading)
        except StopIteration:
            return ""
        section: list[str] = []
        fence: str | None = None
        for line in lines[start + 1 :]:
            marker = fence_marker(line)
            if fence is None and marker is not None:
                fence = marker
            elif fence is not None and marker == fence:
                fence = None
            elif fence is None and is_level_2_heading(line):
                break
            section.append(line)
        return "\n".join(section)

    def lists_decision(self) -> bool:
        """Whether the description's `Decisions on open points` section holds anything
        but blank lines (FR-590-6)."""
        return bool(self.listed_decisions().strip())

    def closing_issue(self) -> ClosingIssue | None:
        """The issue the PR closes, or None (TR-26)."""
        closing = self.closing_issues_references
        if closing.total_count != 1:
            return None
        return closing.nodes[0]

    def closes_sub_issue(self) -> bool:
        """Whether the PR closes one issue, and that issue has a parent issue
        (FR-168)."""
        closing = self.closing_issues_references
        return closing.total_count == 1 and closing.nodes[0].parent is not None


# Markdown still reads a heading or a code fence indented by up to this many spaces as
# one. More makes the line an indented code block.
MARKDOWN_MAX_INDENT = 3


def unindented(line: str) -> str | None:
    """The line without its indent, or None when Markdown reads it as code."""
    text = line.lstrip(" ")
    if len(line) - len(text) > MARKDOWN_MAX_INDENT:
        return None
    return text


def fence_marker(line: str) -> str | None:
    """The fence a line of Markdown opens or closes a code block with, "```" or "~~~",
    or None when it's no fence."""
    text = unindented(line)
    if text is None:
        return None
    return next((m for m in ("```", "~~~") if text.startswith(m)), None)


def is_level_2_heading(line: str) -> bool:
    text = unindented(line)
    return text is not None and text.startswith("## ")


class PullRequestRepository(Reply):
    pull_request: PullRequestToReview


class ReadPullRequestReply(Reply):
    repository: PullRequestRepository


async def read_pull_request(
    graphql: GraphQL, repo: Repo, number: int
) -> PullRequestToReview:
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "number": number,
    }
    reply = await ask(graphql, READ_PULL_REQUEST, variables, ReadPullRequestReply)
    return reply.repository.pull_request
