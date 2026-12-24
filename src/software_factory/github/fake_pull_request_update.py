"""The fake GitHub's handlers of the requests that bring a run's PR up to date, each
named after the request's operation, such as `UpdatePullRequest`."""

from typing import TYPE_CHECKING

from software_factory.github.fake_merge_queue_requests import pull_request_by_id
from software_factory.github.fake_requests import integer, text

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub, Handler


def update_handlers(github: FakeGitHub) -> dict[str, Handler]:
    return {
        "ReadPullRequestState": lambda v: read_pull_request_state(github, v),
        "UpdatePullRequest": lambda v: update_pull_request(github, v),
        "ReadPullRequestAutoMerge": lambda v: read_auto_merge(github, v),
        "DisablePullRequestAutoMerge": lambda v: disable_auto_merge(github, v),
    }


def read_pull_request_state(
    github: FakeGitHub, variables: Mapping[str, JsonValue]
) -> JsonValue:
    pull_request = github.pull_request_or_error(integer(variables, "number"))
    return {"repository": {"pullRequest": {"state": pull_request.state}}}


def update_pull_request(
    github: FakeGitHub, variables: Mapping[str, JsonValue]
) -> JsonValue:
    pull_request = pull_request_by_id(github, variables)
    pull_request.body = text(variables, "body")
    return {"updatePullRequest": {"pullRequest": {"id": pull_request.id}}}


def read_auto_merge(
    github: FakeGitHub, variables: Mapping[str, JsonValue]
) -> JsonValue:
    pull_request = github.pull_request_or_error(integer(variables, "number"))
    request: JsonValue = (
        {"enabledAt": "2026-12-08T11:40:00Z"} if pull_request.auto_merge else None
    )
    return {"repository": {"pullRequest": {"autoMergeRequest": request}}}


def disable_auto_merge(
    github: FakeGitHub, variables: Mapping[str, JsonValue]
) -> JsonValue:
    pull_request_by_id(github, variables).auto_merge = False
    return {"disablePullRequestAutoMerge": {"clientMutationId": None}}
