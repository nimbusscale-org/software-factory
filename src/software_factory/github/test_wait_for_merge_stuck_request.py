import asyncio
import os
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
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.conftest import SetWaitingScript

NUMBER = 39

# So a request that's never stopped fails the test rather than hanging it.
LONGEST_TEST_SECONDS = 30


def test_a_wait_whose_request_hangs_still_ends_at_the_time_limit(
    monkeypatch: pytest.MonkeyPatch, set_waiting_script: SetWaitingScript
) -> None:
    set_waiting_script(time_limit_minutes=7, request_time_limit_seconds=0.05)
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
    github = FakeGitHub(requires_merge_queue=True, pull_requests=[pull_request])
    readings = iter([0.0, 0.0])

    async def hang_after_the_first_look(
        query: str, variables: Mapping[str, JsonValue], /
    ) -> JsonValue:
        if github.operations:
            await asyncio.Event().wait()
        return await github(query, variables)

    async def pause() -> None:
        pass

    monkeypatch.setattr(command, "gh_graphql", hang_after_the_first_look)
    monkeypatch.setattr(command, "read_clock", lambda: next(readings, 7 * 60.0))

    async def wait() -> str:
        async with asyncio.timeout(LONGEST_TEST_SECONDS):
            return await command.wait_for_merge(command.GhApi(), REPO, NUMBER, pause)

    # TR-688-1, TR-688-2.
    assert asyncio.run(wait()) == "ran out of time"


@pytest.mark.parametrize("kind", ["graphql", "post"])
def test_a_request_that_hangs_is_stopped_and_fails(
    monkeypatch: pytest.MonkeyPatch,
    set_waiting_script: SetWaitingScript,
    tmp_path: Path,
    kind: str,
) -> None:
    set_waiting_script(request_time_limit_seconds=2)
    held_open = tmp_path / "held-open"
    os.mkfifo(held_open)
    gh = tmp_path / "gh"
    gh.write_text(f"#!/bin/sh\nexec sleep 40 > '{held_open}'\n")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")

    async def request() -> None:
        api = command.GhApi()
        # The read ends once gh, which holds the pipe open, has ended.
        gh_ended = asyncio.create_task(asyncio.to_thread(held_open.read_bytes))
        async with asyncio.timeout(LONGEST_TEST_SECONDS):
            with pytest.raises(GitHubError, match="took over 2 seconds"):
                await (api("query", {}) if kind == "graphql" else api.post("path"))
            await gh_ended

    # TR-688-2: a gh process that isn't stopped runs past the test's own time limit.
    asyncio.run(request())
