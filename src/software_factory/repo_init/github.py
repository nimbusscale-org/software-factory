"""What the init script reads and changes on GitHub for a project's repo."""

from typing import TYPE_CHECKING

from software_factory.github.api import GraphQL, Reply, Repo, ask
from software_factory.github.board import read_board
from software_factory.github.board_settings import Change, LinkedRepo
from software_factory.github.pull_request import (
    CREATE_PULL_REQUEST,
    BranchRef,
    CreatePullRequestReply,
    PullRequest,
)
from software_factory.github.repo_labels import label_changes
from software_factory.repo_init.files import InitError

if TYPE_CHECKING:
    from pydantic import JsonValue

# The branch the init script's PR comes from. One name, so a second run finds the PR
# that's still open, and adds to it in place of opening another.
INIT_BRANCH = "factory/init"

READ_REPO_TO_SET_UP = """
query ReadRepoToSetUp($owner: String!, $name: String!, $head: String!) {
  repository(owner: $owner, name: $name) {
    id nameWithOwner
    defaultBranchRef { name }
    labels(first: 100) { nodes { id name color description } }
    projectsV2(first: 100) { nodes { id } }
    pullRequests(headRefName: $head, states: OPEN, first: 1) { nodes { id number url } }
  }
}
"""

LINK_REPO = """
mutation LinkRepo($projectId: ID!, $repositoryId: ID!) {
  linkProjectV2ToRepository(input: {
    projectId: $projectId, repositoryId: $repositoryId
  }) {
    repository { id }
  }
}
"""


class NodeId(Reply):
    id: str


class NodeIds(Reply):
    nodes: list[NodeId]


class OpenPullRequests(Reply):
    nodes: list[PullRequest]


class RepoToSetUp(LinkedRepo):
    # None for a repo with no commits.
    default_branch_ref: BranchRef | None
    # The boards the repo is linked to.
    projects_v2: NodeIds
    # The init script's PR, when it's open.
    pull_requests: OpenPullRequests


class ReadRepoToSetUpReply(Reply):
    repository: RepoToSetUp


class LinkedRepository(Reply):
    repository: NodeId


class LinkRepoReply(Reply):
    link_project_v2_to_repository: LinkedRepository


async def read_repo(graphql: GraphQL, repo: Repo) -> RepoToSetUp:
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "head": INIT_BRANCH,
    }
    reply = await ask(graphql, READ_REPO_TO_SET_UP, variables, ReadRepoToSetUpReply)
    # Checked first, so a repo the script can't open a PR on is refused before any
    # change.
    base_branch(reply.repository)
    return reply.repository


def base_branch(found: RepoToSetUp) -> str:
    """The branch the init script's PR goes into (FR-58)."""
    if found.default_branch_ref is None:
        message = (
            f"{found.name_with_owner} has no commits, so there's no branch for the init"
            " script's PR to go into. Push a first commit, such as a README, then run"
            " this again."
        )
        raise InitError(message)
    return found.default_branch_ref.name


async def github_changes(graphql: GraphQL, found: RepoToSetUp) -> list[Change]:
    """Meets FR-53 and FR-52. Sets nothing on the board itself (TD-20)."""
    board, _ = await read_board(graphql)
    changes: list[Change] = []
    if board.id not in {linked.id for linked in found.projects_v2.nodes}:
        line = f"{found.name_with_owner} isn't linked to the board. It gets linked."

        async def link() -> None:
            variables: dict[str, JsonValue] = {
                "projectId": board.id,
                "repositoryId": found.id,
            }
            await ask(graphql, LINK_REPO, variables, LinkRepoReply)

        changes.append(Change((line,), link))
    changes.extend(label_changes(graphql, found))
    return changes


async def open_pull_request(
    graphql: GraphQL, found: RepoToSetUp, body: str
) -> PullRequest:
    """Meets FR-58. The init branch has to be pushed first."""
    variables: dict[str, JsonValue] = {
        "repositoryId": found.id,
        "base": base_branch(found),
        "head": INIT_BRANCH,
        "title": "Set up the repo for the software factory",
        "body": body,
    }
    reply = await ask(graphql, CREATE_PULL_REQUEST, variables, CreatePullRequestReply)
    return reply.create_pull_request.pull_request
