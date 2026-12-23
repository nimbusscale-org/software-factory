"""Tests of what a resumed run leaves on GitHub and in its run folder when the run it
carries on had opened its PR."""

import json
import shutil
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest

from software_factory.github.pull_request import OpenedPullRequestError
from software_factory.loop.conftest import board_status, fake_github, start_run
from software_factory.loop.test_pull_request_job import (
    COPIES,
    resume,
    run_services,
    whole_run,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub

RUN_END = "run-end.json"
KEPT_COPIES = "copies-as-the-pr-opened"


@dataclass
class CopiesKeptAsThePrOpens:
    """Passes each request on to `github`, and keeps the run's copies as they are when
    the PR opens."""

    github: FakeGitHub
    run_files: Path

    async def __call__(
        self, query: str, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        reply = await self.github(query, variables)
        kept = self.run_files / KEPT_COPIES
        if self.github.pull_requests and not kept.exists():
            shutil.copytree(self.run_files / COPIES, kept, symlinks=True)
        return reply


def stop_after_the_finish(github: FakeGitHub, remote: Path, tmp_path: Path) -> None:
    """Runs a run whose comment on its PR fails, and leaves its files as a machine that
    stops just after the finish of opening the PR would."""
    github.broken.add("AddComment")
    services = replace(
        run_services(github, whole_run(), remote, tmp_path),
        graphql=CopiesKeptAsThePrOpens(github, tmp_path),
    )
    with pytest.raises(OpenedPullRequestError):
        start_run(services)
    shutil.rmtree(tmp_path / COPIES)
    (tmp_path / KEPT_COPIES).rename(tmp_path / COPIES)


def test_run_resumed_after_its_pr_opened_records_each_change_and_leaves_the_status(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_after_the_finish(github, remote, tmp_path)
    status = board_status(github)
    services = replace(
        run_services(github, ScriptedQuery([]), remote, tmp_path),
        run_end=tmp_path / RUN_END,
    )

    opened = resume(services)

    record = json.loads((tmp_path / RUN_END).read_text())
    # FR-429-2, TD-527-2: the PR's job hands back which of its changes got through.
    assert record["outcome"] == "opened_pr"
    assert record["pull_request"] == opened.url
    assert [change["got_through"] for change in record["github_changes"]].count(
        False
    ) == 1
    assert len(record["github_changes"]) > 1
    # FR-603-2.
    assert status == "In review"
    # FR-381-9: the run had opened its PR and has no continuation, so the resume leaves
    # the issue's status.
    assert board_status(github) == status
