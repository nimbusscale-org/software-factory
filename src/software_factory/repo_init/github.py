"""What the init script reads and changes on GitHub for a project's repo."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING, NoReturn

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

# What the name of each of the init script's branches starts with, so a second run
# finds the init script's PR that's still open, and adds to it in place of opening
# another.
INIT_BRANCH_PREFIX = "factory/init-"

# A new repo, which the init script is for, has few PRs, so the init script's open PR
# is among the newest 100.
READ_REPO_TO_SET_UP = """
query ReadRepoToSetUp($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    id nameWithOwner isPrivate autoMergeAllowed
    defaultBranchRef { name }
    labels(first: 100) { nodes { id name color description } }
    projectsV2(first: 100) { nodes { id } }
    pullRequests(
      states: OPEN, first: 100, orderBy: {field: CREATED_AT, direction: DESC}
    ) {
      nodes { id number url headRefName isCrossRepository }
    }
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


class OpenPullRequest(PullRequest):
    head_ref_name: str
    # True for a PR from a fork, whose branch isn't in the repo.
    is_cross_repository: bool


class OpenPullRequests(Reply):
    nodes: list[OpenPullRequest]


class RepoToSetUp(LinkedRepo):
    is_private: bool
    # The repo's "Allow auto-merge" setting.
    auto_merge_allowed: bool
    # None for a repo with no commits.
    default_branch_ref: BranchRef | None
    # The boards the repo is linked to.
    projects_v2: NodeIds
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
    }
    reply = await ask(graphql, READ_REPO_TO_SET_UP, variables, ReadRepoToSetUpReply)
    found = reply.repository
    # Here, before any change, so the repo is left as it is (TR-37).
    if found.default_branch_ref is None:
        refuse_repo_with_no_commits(found)
    return found


def init_branch_name(started_at: datetime) -> str:
    """A branch named for the time the init script started, so each of its PRs gets a
    new branch."""
    return f"{INIT_BRANCH_PREFIX}{started_at.astimezone(UTC):%Y%m%d-%H%M%S}"


def find_open_init_pull_request(found: RepoToSetUp) -> OpenPullRequest | None:
    return next(
        (
            pull_request
            for pull_request in found.pull_requests.nodes
            if pull_request.head_ref_name.startswith(INIT_BRANCH_PREFIX)
            and not pull_request.is_cross_repository
        ),
        None,
    )


def refuse_repo_with_no_commits(found: RepoToSetUp) -> NoReturn:
    """Meets TR-37."""
    message = (
        f"{found.name_with_owner} has no commits, so there's no branch for the init"
        " script's PR to go into. Push a first commit, such as a README, then run"
        " this again."
    )
    raise InitError(message)


def base_branch(found: RepoToSetUp) -> str:
    """The branch the init script's PR goes into (FR-58)."""
    if found.default_branch_ref is None:
        refuse_repo_with_no_commits(found)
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
    graphql: GraphQL, found: RepoToSetUp, branch: str, body: str
) -> PullRequest:
    """Meets FR-58. The branch has to be pushed first."""
    variables: dict[str, JsonValue] = {
        "repositoryId": found.id,
        "base": base_branch(found),
        "head": branch,
        "title": "Set up the repo for the software factory",
        "body": body,
    }
    reply = await ask(graphql, CREATE_PULL_REQUEST, variables, CreatePullRequestReply)
    return reply.create_pull_request.pull_request
