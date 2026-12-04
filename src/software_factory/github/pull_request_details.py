"""What the issue tool reads from GitHub about one of the project's PRs."""

from typing import TYPE_CHECKING, Literal

from software_factory.github.api import GraphQL, Reply, Repo, ask
from software_factory.github.issue_details import (
    CommentPage,
    Details,
    IssueComment,
    all_comments,
    none_if_not_found,
)

if TYPE_CHECKING:
    from pydantic import JsonValue

READ_PULL_REQUEST_DETAILS = """
query ReadPullRequestDetails($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      number title body state
      comments(first: 100) {
        pageInfo { hasNextPage endCursor }
        nodes { author { login } body }
      }
    }
  }
}
"""

READ_PULL_REQUEST_COMMENTS = """
query ReadPullRequestComments(
  $owner: String!, $name: String!, $number: Int!, $after: String!
) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      comments(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { author { login } body }
      }
    }
  }
}
"""

type PullRequestState = Literal["OPEN", "CLOSED", "MERGED"]


class PullRequestDetails(Details):
    number: int
    state: PullRequestState
    title: str
    body: str
    comments: list[IssueComment]


class PullRequestDetailsNode(Reply):
    number: int
    title: str
    body: str
    state: PullRequestState
    comments: CommentPage


class DetailsRepository(Reply):
    pull_request: PullRequestDetailsNode


class ReadPullRequestDetailsReply(Reply):
    repository: DetailsRepository


class CommentsPullRequest(Reply):
    comments: CommentPage


class CommentsRepository(Reply):
    pull_request: CommentsPullRequest


class ReadPullRequestCommentsReply(Reply):
    repository: CommentsRepository


async def read_pull_request_details(
    graphql: GraphQL, repo: Repo, number: int
) -> PullRequestDetails | None:
    """The PR whose number is `number` in `repo`, with all its comments, or None when
    the repo has none."""
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "number": number,
    }
    request = ask(
        graphql, READ_PULL_REQUEST_DETAILS, variables, ReadPullRequestDetailsReply
    )
    reply = await none_if_not_found(request, "pullRequest")
    if reply is None:
        return None
    node = reply.repository.pull_request

    async def next_page(cursor: str) -> CommentPage | None:
        request = ask(
            graphql,
            READ_PULL_REQUEST_COMMENTS,
            {**variables, "after": cursor},
            ReadPullRequestCommentsReply,
        )
        later = await none_if_not_found(request, "pullRequest")
        return None if later is None else later.repository.pull_request.comments

    comments = await all_comments(node.comments, next_page)
    if comments is None:
        return None
    return PullRequestDetails(
        number=node.number,
        state=node.state,
        title=node.title,
        body=node.body,
        comments=comments,
    )
