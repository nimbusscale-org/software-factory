"""The requests that check whether a PR is open, and change its description."""

from typing import TYPE_CHECKING

from software_factory.github.api import GraphQL, Reply, Repo, ask

if TYPE_CHECKING:
    from pydantic import JsonValue

READ_PULL_REQUEST_STATE = """
query ReadPullRequestState($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) { pullRequest(number: $number) { state } }
}
"""

UPDATE_PULL_REQUEST = """
mutation UpdatePullRequest($pullRequestId: ID!, $body: String!) {
  updatePullRequest(input: {pullRequestId: $pullRequestId, body: $body}) {
    pullRequest { id }
  }
}
"""


class PullRequestNotOpenError(Exception):
    """The run's PR was closed or merged before a continuation could put its work on
    it."""


class PullRequestState(Reply):
    # GitHub's PullRequestState: OPEN, CLOSED or MERGED.
    state: str


class StateRepository(Reply):
    pull_request: PullRequestState


class ReadPullRequestStateReply(Reply):
    repository: StateRepository


class ChangedPullRequest(Reply):
    id: str


class UpdatedDescription(Reply):
    pull_request: ChangedPullRequest


class UpdatePullRequestReply(Reply):
    update_pull_request: UpdatedDescription


async def check_open(graphql: GraphQL, repo: Repo, number: int) -> None:
    """Meets FR-744-20. Raises PullRequestNotOpenError when the PR isn't open."""
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "number": number,
    }
    reply = await ask(
        graphql, READ_PULL_REQUEST_STATE, variables, ReadPullRequestStateReply
    )
    state = reply.repository.pull_request.state
    if state != "OPEN":
        message = (
            f"The run's PR isn't open, since it's {state.lower()}, so the factory put"
            " nothing on it. The continuation's change is in the run's working copy, on"
            " the machine that ran the run."
        )
        raise PullRequestNotOpenError(message)


async def change_description(graphql: GraphQL, node_id: str, body: str) -> None:
    """Gives the PR whose GraphQL node ID is `node_id` the description `body`."""
    variables: dict[str, JsonValue] = {"pullRequestId": node_id, "body": body}
    await ask(graphql, UPDATE_PULL_REQUEST, variables, UpdatePullRequestReply)
