"""Tests that the record of a run's end holds the progress comment's last update."""

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.github.api import GitHubError
from software_factory.github.fake_github import FakeIssue
from software_factory.loop.conftest import ISSUE_BODY, ISSUE_NUMBER, implementer_turn
from software_factory.loop.run import RunEndedError
from software_factory.loop.test_run_progress_comment import (
    ProgressGitHub,
    passing_roles,
    progress_services,
    run_to_its_end,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue

    from software_factory.loop.run import Services

OPENED = "**Run opened its PR:**"
ENDED = "**Run ended without a PR:**"


@dataclass
class FailsUpdates(ProgressGitHub):
    """A fake GitHub on which each update of the progress comment that holds
    `fails_with` fails."""

    fails_with: str = "Run started"
    # What each of those updates raises.
    error: Exception | None = None

    async def __call__(
        self, query: str, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        updates = "mutation UpdateComment" in query
        if self.error and updates and self.fails_with in str(variables["body"]):
            raise self.error
        return await super().__call__(query, variables)


def github_that_fails(fails_with: str, error: Exception | None) -> FailsUpdates:
    issue = FakeIssue(number=ISSUE_NUMBER, title="Add the tiles", body=ISSUE_BODY)
    return FailsUpdates(issues=[issue], fails_with=fails_with, error=error)


def recording(services: Services, tmp_path: Path) -> Services:
    return replace(services, run_end=tmp_path / "run-end.json")


def recorded_updates(tmp_path: Path) -> list[tuple[bool, str | None]]:
    """Whether each recorded update of the progress comment got through, and its
    error."""
    record = json.loads((tmp_path / "run-end.json").read_text())
    return [
        (change["got_through"], change["error"])
        for change in record["github_changes"]
        if change["change"] == "Update the progress comment"
    ]


@pytest.mark.parametrize(
    ("fails", "recorded"),
    [
        ((OPENED, None), (True, None)),
        ((OPENED, GitHubError("HTTP 502")), (False, "HTTP 502")),
        ((OPENED, ValueError("Odd.")), (False, "ValueError('Odd.')")),
        # An earlier update that failed says nothing of the last one.
        (("**Now:**", GitHubError("HTTP 502")), (True, None)),
    ],
)
def test_run_that_opens_its_pr_records_the_last_update(
    remote: Path,
    tmp_path: Path,
    fails: tuple[str, Exception | None],
    recorded: tuple[bool, str | None],
) -> None:
    github = github_that_fails(*fails)
    services = progress_services(github, passing_roles(github.clock), remote, tmp_path)

    pull_request = run_to_its_end(recording(services, tmp_path))

    # FR-429-2.
    assert recorded_updates(tmp_path) == [recorded]
    record = json.loads((tmp_path / "run-end.json").read_text())
    assert record["outcome"] == "opened_pr"
    assert record["pull_request"] == pull_request.url


def test_run_that_ends_without_a_pr_records_the_last_update(
    remote: Path, tmp_path: Path
) -> None:
    github = github_that_fails(ENDED, GitHubError("HTTP 502"))
    roles = ScriptedQuery([implementer_turn({}, "Stop", stopped="No tool.")])
    services = progress_services(github, roles, remote, tmp_path)

    with pytest.raises(RunEndedError):
        run_to_its_end(recording(services, tmp_path))

    # FR-429-2.
    assert recorded_updates(tmp_path) == [(False, "HTTP 502")]


def test_run_opens_its_pr_when_the_last_update_cant_be_recorded(
    remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replaces = Path.replace

    def full(path: Path, target: Path) -> Path:
        if target.name == "run-end.json":
            message = "No space left on device"
            raise OSError(message)
        return replaces(path, target)

    monkeypatch.setattr(Path, "replace", full)
    github = github_that_fails(OPENED, None)
    services = progress_services(github, passing_roles(github.clock), remote, tmp_path)

    pull_request = run_to_its_end(recording(services, tmp_path))

    # FR-429-2: the record of how the run ended stays whole.
    record = json.loads((tmp_path / "run-end.json").read_text())
    assert record["pull_request"] == pull_request.url
