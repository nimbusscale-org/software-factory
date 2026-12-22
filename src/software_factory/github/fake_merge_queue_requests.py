"""The fake GitHub's handlers of the requests about the merge queue and the waiting
script's requests, each named after the request's operation, such as
`EnablePullRequestAutoMerge`, or after the REST request it answers."""

import re
import zlib
from typing import TYPE_CHECKING

from software_factory.github.api import GitHubError
from software_factory.github.fake_requests import (
    BadRequestError,
    expect,
    integer,
    text,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue

    from software_factory.github.fake_github import (
        FakeCheck,
        FakeGitHub,
        FakePullRequest,
        Handler,
    )


def merge_queue_handlers(github: FakeGitHub) -> dict[str, Handler]:
    return {
        "ReadPullRequestMergeQueue": lambda v: read_pull_request_merge_queue(github, v),
        "EnablePullRequestAutoMerge": lambda v: enable_pull_request_auto_merge(
            github, v
        ),
        "EnqueuePullRequest": lambda v: enqueue_pull_request(github, v),
        "ReadPullRequestToWaitFor": lambda v: read_pr_to_wait_for(github, v),
        "ReadCommit": lambda v: read_commit(github, v),
    }


def read_pull_request_merge_queue(
    github: FakeGitHub, variables: Mapping[str, JsonValue]
) -> JsonValue:
    pull_request = github.pull_request_or_error(integer(variables, "number"))
    enabled = base_requires_merge_queue(github, pull_request)
    node: dict[str, JsonValue] = {"isMergeQueueEnabled": enabled}
    return {"repository": {"pullRequest": node}}


def enable_pull_request_auto_merge(
    github: FakeGitHub, variables: Mapping[str, JsonValue]
) -> JsonValue:
    pull_request = pull_request_by_id(github, variables)
    if base_requires_merge_queue(github, pull_request) and pull_request.checks_passed:
        pull_request.in_merge_queue = True
        event = "AddedToMergeQueueEvent"
    else:
        pull_request.auto_merge = True
        event = "AutoMergeEnabledEvent"
    node_id = f"{event}_{len(pull_request.timeline)}"
    pull_request.timeline.append({"__typename": event, "id": node_id})
    return {"enablePullRequestAutoMerge": {"clientMutationId": None}}


def enqueue_pull_request(
    github: FakeGitHub, variables: Mapping[str, JsonValue]
) -> JsonValue:
    pull_request = pull_request_by_id(github, variables)
    if pull_request.blocked:
        message = "A request to GitHub failed: the PR can't join the merge queue"
        raise GitHubError(message)
    pull_request.in_merge_queue = True
    pull_request.timeline.append({"__typename": "AddedToMergeQueueEvent"})
    return {"enqueuePullRequest": {"clientMutationId": None}}


def pull_request_by_id(
    github: FakeGitHub, variables: Mapping[str, JsonValue]
) -> FakePullRequest:
    node_id = text(variables, "pullRequestId")
    pull_request = next((p for p in github.pull_requests if p.id == node_id), None)
    if pull_request is None:
        message = f"pullRequestId isn't a PR's node ID: {node_id!r}"
        raise BadRequestError(message)
    return pull_request


def base_requires_merge_queue(
    github: FakeGitHub, pull_request: FakePullRequest
) -> bool:
    return github.requires_merge_queue and pull_request.base == github.default_branch


def read_pr_to_wait_for(
    github: FakeGitHub, variables: Mapping[str, JsonValue]
) -> JsonValue:
    pull_request = github.pull_request_or_error(integer(variables, "number"))
    commit: dict[str, JsonValue] = {
        "statusCheckRollup": check_rollup(pull_request.id, pull_request.checks)
    }
    auto_merge: JsonValue = (
        {"enabledAt": "2026-12-08T11:40:00Z"} if pull_request.auto_merge else None
    )
    node: dict[str, JsonValue] = {
        "id": pull_request.id,
        "state": pull_request.state,
        "headRefOid": pull_request.head_oid,
        "mergeable": pull_request.mergeable,
        "mergeStateStatus": "BLOCKED" if pull_request.blocked else "CLEAN",
        "isInMergeQueue": pull_request.in_merge_queue,
        "isMergeQueueEnabled": base_requires_merge_queue(github, pull_request),
        "autoMergeRequest": auto_merge,
        "commits": {"nodes": [{"commit": commit}]},
        "timelineItems": {"nodes": list(pull_request.timeline)},
    }
    return {"repository": {"id": "R_repo", "pullRequest": node}}


def read_commit(github: FakeGitHub, variables: Mapping[str, JsonValue]) -> JsonValue:
    oid = text(variables, "oid")
    commit = github.commits.get(oid)
    if commit is None:
        return {"repository": {"object": None}}
    parents: list[JsonValue] = [{"oid": parent} for parent in commit.parents]
    node: dict[str, JsonValue] = {
        "parents": {"nodes": parents},
        "statusCheckRollup": check_rollup(oid, commit.checks),
    }
    return {"repository": {"object": node}}


def rerun_failed_jobs(github: FakeGitHub, repo: str, path: str) -> JsonValue:
    match = re.fullmatch(r"repos/(\S+)/actions/runs/(\d+)/rerun-failed-jobs", path)
    if match is None:
        message = f"A POST request the fake GitHub doesn't answer: {path}"
        raise BadRequestError(message)
    expect("the repo", holds=match.group(1) == repo)
    number = int(match.group(2))
    check = all_workflow_runs(github).get(number)
    if check is None:
        message = f"No workflow run has the ID {number}"
        raise BadRequestError(message)
    check.reruns += 1
    check.conclusion = None
    return {}


def check_rollup(holder: str, checks: list[FakeCheck]) -> JsonValue:
    """`holder` is the PR's node ID for the checks on its head, or the commit's oid for
    the checks of a commit in `FakeGitHub.commits`. GitHub gives null for a commit with
    no checks."""
    if not checks:
        return None
    nodes: list[JsonValue] = [
        {
            "__typename": "CheckRun",
            "name": check.name,
            "conclusion": check.conclusion,
            "completedAt": None if check.conclusion is None else "2026-12-08T11:45:00Z",
            "checkSuite": {"workflowRun": {"databaseId": run_id(holder, index)}},
        }
        for index, check in enumerate(checks)
    ]
    return {"contexts": {"nodes": nodes}}


def all_workflow_runs(github: FakeGitHub) -> dict[int, FakeCheck]:
    """Each check, by the ID of its workflow run, which holds only that check."""
    checks_by_holder = {p.id: p.checks for p in github.pull_requests}
    checks_by_holder.update({oid: c.checks for oid, c in github.commits.items()})
    return {
        run_id(holder, index): check
        for holder, checks in checks_by_holder.items()
        for index, check in enumerate(checks)
    }


def run_id(holder: str, index: int) -> int:
    """A number that stays the same for the check, from its holder and its place."""
    return zlib.crc32(f"{holder}_{index}".encode())
