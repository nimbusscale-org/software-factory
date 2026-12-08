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
    # The PR's description.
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
        for line in lines[start + 1 :]:
            if line.startswith("## "):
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
