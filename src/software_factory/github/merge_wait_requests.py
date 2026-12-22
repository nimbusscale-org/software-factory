"""Requests to GitHub that read a PR, its merge queue events and pushes, and a commit's
parents and checks, and that run a workflow run's failed jobs again."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from pydantic import AwareDatetime, Field

from software_factory.github.api import GraphQL, Reply, Repo, ask

if TYPE_CHECKING:
    from datetime import datetime

    from pydantic import JsonValue

CHECKS_FRAGMENT = """
fragment Checks on StatusCheckRollup {
  contexts(first: 100) {
    nodes {
      __typename
      ... on CheckRun {
        name
        conclusion
        completedAt
        checkSuite { workflowRun { databaseId } }
      }
    }
  }
}
"""

READ_PULL_REQUEST = (
    """
query ReadPullRequestToWaitFor($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    id
    pullRequest(number: $number) {
      id
      state
      headRefOid
      mergeable
      mergeStateStatus
      isInMergeQueue
      isMergeQueueEnabled
      autoMergeRequest { enabledAt }
      commits(last: 1) { nodes { commit { statusCheckRollup { ...Checks } } } }
      timelineItems(
        last: 100
        itemTypes: [
          ADDED_TO_MERGE_QUEUE_EVENT
          REMOVED_FROM_MERGE_QUEUE_EVENT
          AUTO_MERGE_ENABLED_EVENT
          PULL_REQUEST_COMMIT
          HEAD_REF_FORCE_PUSHED_EVENT
        ]
      ) {
        nodes {
          __typename
          ... on RemovedFromMergeQueueEvent { reason beforeCommit { oid } }
        }
      }
    }
  }
}
"""
    + CHECKS_FRAGMENT
)

READ_COMMIT = (
    """
query ReadCommit($owner: String!, $name: String!, $oid: GitObjectID!) {
  repository(owner: $owner, name: $name) {
    object(oid: $oid) {
      ... on Commit {
        parents(first: 10) { nodes { oid } }
        statusCheckRollup { ...Checks }
      }
    }
  }
}
"""
    + CHECKS_FRAGMENT
)


class WaitingApi(GraphQL, Protocol):
    """GitHub's GraphQL API, and one POST request to its REST API."""

    async def post(self, path: str, /) -> JsonValue:
        """Sends a POST request with no body to a path such as `repos/<owner>/<name>`,
        and hands back the reply's JSON."""
        ...


ADDED = "AddedToMergeQueueEvent"
REMOVAL = "RemovedFromMergeQueueEvent"
MERGE_QUEUE_EVENTS = frozenset({ADDED, REMOVAL, "AutoMergeEnabledEvent"})
PUSHES = frozenset({"PullRequestCommit", "HeadRefForcePushedEvent"})


class WorkflowRun(Reply):
    database_id: int


class CheckSuite(Reply):
    # None for a check suite that isn't a GitHub Actions workflow run.
    workflow_run: WorkflowRun | None = None


class CheckContext(Reply):
    """A check run, or a commit status, which has only its `typename` here."""

    typename: str = Field(alias="__typename")
    name: str | None = None
    # None while the check runs.
    conclusion: str | None = None
    # Not strict, since GitHub gives a time as text.
    completed_at: AwareDatetime | None = Field(default=None, strict=False)
    check_suite: CheckSuite | None = None


class CheckContexts(Reply):
    nodes: list[CheckContext]


class CheckRollup(Reply):
    contexts: CheckContexts


class CommitOid(Reply):
    oid: str


class CommitParents(Reply):
    nodes: list[CommitOid]


class Commit(Reply):
    # None when the request doesn't ask for them.
    parents: CommitParents | None = None
    # None on a commit with no checks, and on an object that isn't a commit.
    status_check_rollup: CheckRollup | None = None


class CommitNode(Reply):
    commit: Commit


class Commits(Reply):
    nodes: list[CommitNode]


class TimelineItem(Reply):
    typename: str = Field(alias="__typename")
    reason: str | None = None
    # The merge queue's own merge commit, which its checks tested.
    before_commit: CommitOid | None = None


class Timeline(Reply):
    nodes: list[TimelineItem]


class AutoMergeRequest(Reply):
    enabled_at: str | None


class WaitedPullRequest(Reply):
    id: str
    state: str
    head_ref_oid: str
    mergeable: str
    # BLOCKED while something the base branch requires is missing, such as a review.
    merge_state_status: str
    is_in_merge_queue: bool
    is_merge_queue_enabled: bool
    # None when auto-merge is off. The timeline doesn't show that, since it keeps its
    # AutoMergeEnabledEvent after auto-merge is turned off.
    auto_merge_request: AutoMergeRequest | None
    # The PR's head commit.
    commits: Commits
    timeline_items: Timeline


class WaitedRepository(Reply):
    id: str
    pull_request: WaitedPullRequest


class ReadPullRequestReply(Reply):
    repository: WaitedRepository


class CommitRepository(Reply):
    object: Commit | None


class ReadCommitReply(Reply):
    repository: CommitRepository


@dataclass(frozen=True)
class Check:
    name: str
    conclusion: str | None
    completed_at: datetime | None
    # The GitHub Actions workflow run the check is a job of, or None for a check from
    # elsewhere, which the script can't run again.
    run_id: int | None


async def read_pull_request(
    graphql: GraphQL, repo: Repo, number: int
) -> WaitedRepository:
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "number": number,
    }
    reply = await ask(graphql, READ_PULL_REQUEST, variables, ReadPullRequestReply)
    return reply.repository


def head_checks(pull_request: WaitedPullRequest) -> list[Check]:
    commits = pull_request.commits.nodes
    return checks_of(commits[-1].commit) if commits else []


async def read_commit(graphql: GraphQL, repo: Repo, oid: str) -> Commit | None:
    """The commit's parents and checks, or None when GitHub has no commit `oid`."""
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "oid": oid,
    }
    reply = await ask(graphql, READ_COMMIT, variables, ReadCommitReply)
    return reply.repository.object


def parent_oids(commit: Commit) -> list[str]:
    return [] if commit.parents is None else [p.oid for p in commit.parents.nodes]


def checks_of(commit: Commit) -> list[Check]:
    """The commit's check runs. Its commit statuses are left out, since GitHub Actions
    reports each job as a check run, and GitHub can't run a commit status again."""
    if commit.status_check_rollup is None:
        return []
    return [
        Check(
            name=node.name,
            conclusion=node.conclusion,
            completed_at=node.completed_at,
            run_id=None
            if node.check_suite.workflow_run is None
            else node.check_suite.workflow_run.database_id,
        )
        for node in commit.status_check_rollup.contexts.nodes
        if node.name is not None and node.check_suite is not None
    ]


async def rerun_failed_jobs(api: WaitingApi, repo: Repo, run_id: int) -> None:
    """Has GitHub Actions run the workflow run's failed jobs again. GitHub accepts a
    request to run a check suite again only from a GitHub App, so the script asks GitHub
    Actions instead."""
    await api.post(f"repos/{repo}/actions/runs/{run_id}/rerun-failed-jobs")
