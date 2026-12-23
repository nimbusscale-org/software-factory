import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.github import wait_for_merge as command
from software_factory.github.api import GitHubError
from software_factory.github.fake_github import (
    REPO,
    FakeCheck,
    FakeGitHub,
    FakePullRequest,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue

    from software_factory.github.conftest import SetWaitingScript

NUMBER = 39

LIMIT_MINUTES = 7


@pytest.fixture
def github(
    monkeypatch: pytest.MonkeyPatch, set_waiting_script: SetWaitingScript
) -> FakeGitHub:
    """A PR in the merge queue, with a clock that reads 0 at the start and after the
    first look, then the time limit."""
    set_waiting_script(time_limit_minutes=LIMIT_MINUTES)
    readings = iter([0.0, 0.0])
    monkeypatch.setattr(
        command, "read_clock", lambda: next(readings, LIMIT_MINUTES * 60.0)
    )
    pull_request = FakePullRequest(
        number=NUMBER,
        base="main",
        head="factory/issue-7-20261208-120000",
        title="Deal the tiles",
        body="Deals the tiles.",
        checks_passed=True,
        in_merge_queue=True,
        checks=[FakeCheck(name="make-check", conclusion="SUCCESS")],
    )
    return FakeGitHub(requires_merge_queue=True, pull_requests=[pull_request])


def test_a_pr_that_merged_by_the_look_at_the_time_limit_ends_with_merged(
    github: FakeGitHub,
) -> None:
    async def merge() -> None:
        github.pull_requests[0].in_merge_queue = False
        github.pull_requests[0].state = "MERGED"

    line = asyncio.run(command.wait_for_merge(github, REPO, NUMBER, merge))

    # TR-688-1: the script checks the time only after the look.
    assert line == "merged"


def test_a_failed_look_at_the_time_limit_ends_the_wait_too(
    github: FakeGitHub,
) -> None:
    class RefusingAfterTheFirstLook:
        async def __call__(
            self, query: str, variables: Mapping[str, JsonValue], /
        ) -> JsonValue:
            if github.operations:
                message = "A request to GitHub failed: gh: HTTP 502"
                raise GitHubError(message)
            return await github(query, variables)

        async def post(self, path: str, /) -> JsonValue:
            return await github.post(path)

    async def pause() -> None:
        pass

    api = RefusingAfterTheFirstLook()
    line = asyncio.run(command.wait_for_merge(api, REPO, NUMBER, pause))

    # TR-688-1.
    assert line == "ran out of time"
