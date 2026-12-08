"""The fake GitHub's handlers of the requests about the merge queue, each named after
the request's operation, such as `EnablePullRequestAutoMerge`."""

from typing import TYPE_CHECKING

from software_factory.github.fake_requests import BadRequestError, integer, text

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub, FakePullRequest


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
    node_id = text(variables, "pullRequestId")
    pull_request = next((p for p in github.pull_requests if p.id == node_id), None)
    if pull_request is None:
        message = f"pullRequestId isn't a PR's node ID: {node_id!r}"
        raise BadRequestError(message)
    if base_requires_merge_queue(github, pull_request) and pull_request.checks_passed:
        pull_request.in_merge_queue = True
    else:
        pull_request.auto_merge = True
    return {"enablePullRequestAutoMerge": {"clientMutationId": None}}


def base_requires_merge_queue(
    github: FakeGitHub, pull_request: FakePullRequest
) -> bool:
    return github.requires_merge_queue and pull_request.base == github.default_branch
