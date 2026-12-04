import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.github.api import GitHubError
from software_factory.github.fake_github import REPO, FakeGitHub, FakePullRequest
from software_factory.github.pull_request_details import read_pull_request_details

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue


def test_merged_pull_request_reads_as_merged() -> None:
    pull_request = FakePullRequest(
        number=3, base="main", head="tiles", title="Tiles", body="", state="MERGED"
    )
    github = FakeGitHub(pull_requests=[pull_request])
    github.comments[pull_request.id] = [f"Comment {n}." for n in range(1, 151)]

    details = asyncio.run(read_pull_request_details(github, REPO, 3))

    # TD-66: a PR's state tells a merged PR from one closed without merging.
    assert details is not None
    assert details.state == "MERGED"
    # TD-66: the comments past the first page come from the query for comments.
    assert len(details.comments) == 150
    assert github.operations == ["ReadPullRequestDetails", "ReadPullRequestComments"]


def test_repo_github_cant_find_is_an_error() -> None:
    async def no_repo(_query: str, _variables: Mapping[str, JsonValue]) -> JsonValue:
        error = "Could not resolve to a Repository with the name 'example-repo'."
        errors: list[JsonValue] = [
            {"type": "NOT_FOUND", "path": ["repository"], "message": error}
        ]
        reply: JsonValue = {"data": {"repository": None}, "errors": errors}
        message = f"A request to GitHub failed: gh: {error}"
        raise GitHubError(message, reply)

    # TR-31: only a PR the repo doesn't have is an answer. Any other failure raises,
    # so the tool keeps it and the role's job aborts.
    with pytest.raises(GitHubError, match="Could not resolve to a Repository"):
        asyncio.run(read_pull_request_details(no_repo, REPO, 3))
