from typing import TYPE_CHECKING

from software_factory.github.api import GraphQL, Reply, Repo, ask

if TYPE_CHECKING:
    from pydantic import JsonValue

READ_MERGE_QUEUE = """
query ReadPullRequestMergeQueue($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) { isMergeQueueEnabled }
  }
}
"""

# GitHub adds a PR to the merge queue only once its required checks have passed. On
# a branch that requires the merge queue, GitHub answers this request by adding the
# PR to the merge queue at once when it can queue it, and otherwise by turning on
# auto-merge, which adds the PR once its required checks pass. So this one request
# works whether or not the PR's checks have passed. `gh pr merge` sends this request
# on such a branch too.
# The merge queue's own setting decides the merge method, so the request gives none.
ENABLE_AUTO_MERGE = """
mutation EnablePullRequestAutoMerge($pullRequestId: ID!) {
  enablePullRequestAutoMerge(input: {pullRequestId: $pullRequestId}) {
    clientMutationId
  }
}
"""

# While a PR's auto-merge is already on, ENABLE_AUTO_MERGE does nothing new, even when
# the PR's checks have passed. This request adds such a PR to the merge queue.
ENQUEUE = """
mutation EnqueuePullRequest($pullRequestId: ID!) {
  enqueuePullRequest(input: {pullRequestId: $pullRequestId}) {
    clientMutationId
  }
}
"""

READ_AUTO_MERGE = """
query ReadPullRequestAutoMerge($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) { autoMergeRequest { enabledAt } }
  }
}
"""

DISABLE_AUTO_MERGE = """
mutation DisablePullRequestAutoMerge($pullRequestId: ID!) {
  disablePullRequestAutoMerge(input: {pullRequestId: $pullRequestId}) {
    clientMutationId
  }
}
"""


class MergeQueuePullRequest(Reply):
    is_merge_queue_enabled: bool


class MergeQueueRepository(Reply):
    pull_request: MergeQueuePullRequest


class ReadMergeQueueReply(Reply):
    repository: MergeQueueRepository


class EnabledAutoMerge(Reply):
    client_mutation_id: str | None


class EnableAutoMergeReply(Reply):
    enable_pull_request_auto_merge: EnabledAutoMerge


class Enqueued(Reply):
    client_mutation_id: str | None


class EnqueueReply(Reply):
    enqueue_pull_request: Enqueued


class AutoMergeRequest(Reply):
    enabled_at: str | None


class AutoMergePullRequest(Reply):
    # None when the PR's auto-merge is off.
    auto_merge_request: AutoMergeRequest | None


class AutoMergeRepository(Reply):
    pull_request: AutoMergePullRequest


class ReadAutoMergeReply(Reply):
    repository: AutoMergeRepository


class DisabledAutoMerge(Reply):
    client_mutation_id: str | None


class DisableAutoMergeReply(Reply):
    disable_pull_request_auto_merge: DisabledAutoMerge


async def join_merge_queue(
    graphql: GraphQL, repo: Repo, number: int, node_id: str
) -> None:
    """Has GitHub add the PR to the merge queue once its required checks pass, when
    the PR's base branch requires the merge queue. Otherwise it only asks GitHub
    whether the branch requires the merge queue.

    `number` is the PR's number, and `node_id` its GraphQL node ID.
    """
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "number": number,
    }
    reply = await ask(graphql, READ_MERGE_QUEUE, variables, ReadMergeQueueReply)
    # GitHub turns on a branch's merge queue only by having the branch require it.
    if not reply.repository.pull_request.is_merge_queue_enabled:
        return
    variables = {"pullRequestId": node_id}
    await ask(graphql, ENABLE_AUTO_MERGE, variables, EnableAutoMergeReply)


async def add_to_merge_queue(graphql: GraphQL, node_id: str) -> None:
    """Adds the PR to the merge queue at once. `node_id` is its GraphQL node ID."""
    await ask(graphql, ENQUEUE, {"pullRequestId": node_id}, EnqueueReply)


async def turn_off_auto_merge(
    graphql: GraphQL, repo: Repo, number: int, node_id: str
) -> None:
    """Turns off the PR's auto-merge when it's on. A PR that's in the merge queue stays
    there.

    `number` is the PR's number, and `node_id` its GraphQL node ID.
    """
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "number": number,
    }
    reply = await ask(graphql, READ_AUTO_MERGE, variables, ReadAutoMergeReply)
    if reply.repository.pull_request.auto_merge_request is None:
        return
    variables = {"pullRequestId": node_id}
    await ask(graphql, DISABLE_AUTO_MERGE, variables, DisableAutoMergeReply)
