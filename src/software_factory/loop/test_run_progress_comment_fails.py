"""Tests of a run whose progress comment can't be posted or updated."""

import asyncio
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

import pytest

from software_factory.config import factory_config
from software_factory.github.api import GitHubError
from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.loop.conftest import (
    ISSUE_BODY,
    ISSUE_NUMBER,
    STARTED,
    doc_reviewer_turn,
    implementer_turn,
    quality_reviewer_turn,
    services,
)
from software_factory.loop.run import RunRequest, run
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.pull_request import PullRequest

POST = "mutation AddComment"
UPDATE = "mutation UpdateComment"
# Stops a run that waits for a request that never ends.
TEST_LIMIT_SECONDS = 60


@dataclass
class FailingGitHub(FakeGitHub):
    """A fake GitHub on which a request for the progress comment can fail."""

    # The start of the mutation that fails, `POST` or `UPDATE`.
    fails: str = POST
    # How many of those requests fail, from the first.
    failures: int = 1000
    # Whether a request that fails never ends, in place of ending with an error.
    hangs: bool = False
    failed: int = 0
    # How many requests that never end were stopped.
    stopped: int = 0
    # The progress comment as it stands, one for each time it was posted.
    posted: list[str] = field(default_factory=list)

    async def __call__(
        self, query: str, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        on_issue = variables.get("subjectId") == self.issue(ISSUE_NUMBER).id
        posts = POST in query and on_issue
        updates = UPDATE in query
        if (posts or updates) and self.fails in query and self.failed < self.failures:
            self.failed += 1
            await self.fail()
        if posts:
            self.posted.append(str(variables["body"]))
            edge: JsonValue = {"node": {"id": "IC_progress"}}
            return {"data": {"addComment": {"commentEdge": edge}}}
        if updates:
            assert variables["id"] == "IC_progress"
            self.posted[-1] = str(variables["body"])
            reply: JsonValue = {"issueComment": {"id": "IC_progress"}}
            return {"data": {"updateIssueComment": reply}}
        return await super().__call__(query, variables)

    async def fail(self) -> None:
        if self.hangs:
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                self.stopped += 1
                raise
        message = "A request to GitHub failed: gh: HTTP 502"
        raise GitHubError(message)


def failing_github() -> FailingGitHub:
    issue = FakeIssue(number=ISSUE_NUMBER, title="Add the tiles", body=ISSUE_BODY)
    return FailingGitHub(issues=[issue])


def run_to_its_pr(github: FailingGitHub, remote: Path, tmp_path: Path) -> PullRequest:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    run_services = replace(
        services(github, roles, remote, tmp_path / "copies"),
        progress=tmp_path / "progress.json",
    )
    request = RunRequest(repo=REPO, issue_number=ISSUE_NUMBER, started_at=STARTED)

    async def limited() -> PullRequest:
        async with asyncio.timeout(TEST_LIMIT_SECONDS):
            return await run(request, run_services)

    return asyncio.run(limited())


@pytest.mark.parametrize("fails", [POST, UPDATE])
def test_run_carries_on_when_its_progress_comment_fails(
    remote: Path, tmp_path: Path, fails: str
) -> None:
    github = replace(failing_github(), fails=fails)

    pull_request = run_to_its_pr(github, remote, tmp_path)

    # FR-745-6.
    assert github.failed > 0
    assert [opened.number for opened in github.pull_requests] == [pull_request.number]


@pytest.mark.parametrize("fails", [POST, UPDATE])
def test_next_update_makes_up_for_one_that_failed(
    remote: Path, tmp_path: Path, fails: str
) -> None:
    github = replace(failing_github(), fails=fails, failures=1)

    pull_request = run_to_its_pr(github, remote, tmp_path)

    assert github.failed == 1
    # FR-745-6, FR-745-3: an update posts the comment when there's none yet, and each
    # one sends the whole comment.
    [comment] = github.posted
    assert "- **Admission phase:** " in comment
    assert "- **Implementer, the issue's work:** " in comment
    assert pull_request.url in comment


@pytest.mark.parametrize("fails", [POST, UPDATE])
def test_request_for_the_progress_comment_stops_at_its_time_limit(
    remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fails: str
) -> None:
    limits = factory_config().progress_comment
    # The config is frozen, so this sets the value past its own check.
    monkeypatch.setitem(vars(limits), "request_time_limit_seconds", 0.05)
    github = replace(failing_github(), fails=fails, hangs=True)

    pull_request = run_to_its_pr(github, remote, tmp_path)

    # TR-745-1.
    assert github.stopped > 0
    assert github.stopped == github.failed
    # FR-745-6.
    assert [opened.number for opened in github.pull_requests] == [pull_request.number]
