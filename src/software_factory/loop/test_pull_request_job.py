"""Tests of opening the run's PR as a job in the job list, which a resumed run doesn't
do again once it has a finish."""

import asyncio
import json
import shutil
from dataclasses import dataclass, field, replace
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.github.fake_github import REPO
from software_factory.github.pull_request import OpenedPullRequestError
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    RUN_BRANCH,
    STARTED,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunRequest, run
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.github.pull_request import PullRequest
    from software_factory.loop.run import Services

type Line = dict[str, JsonValue]

JOB_LIST = "jobs.jsonl"
COPIES = "copies"
KEPT_COPIES = "kept-copies"


@dataclass
class WatchedGitHub:
    """Passes each request on to `github`. It keeps the run's copies as they are when
    the PR opens, and how many finishes of opening the PR the job list holds at each
    change on GitHub after that."""

    github: FakeGitHub
    run_files: Path
    finishes_seen: list[int] = field(default_factory=list)

    async def __call__(
        self, query: str, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        opened_before = bool(self.github.pull_requests)
        mutations_before = len(self.github.mutations)
        reply = await self.github(query, variables)
        if not self.github.pull_requests:
            return reply
        if not opened_before:
            shutil.copytree(
                self.run_files / COPIES, self.run_files / KEPT_COPIES, symlinks=True
            )
        elif len(self.github.mutations) > mutations_before:
            self.finishes_seen.append(len(pull_request_finishes(self.run_files)))
        return reply


def run_services(
    github: FakeGitHub, roles: ScriptedQuery, remote: Path, tmp_path: Path
) -> Services:
    return replace(
        services(github, roles, remote, tmp_path / COPIES),
        job_list=tmp_path / JOB_LIST,
    )


def whole_run() -> ScriptedQuery:
    return ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )


def resume(services: Services) -> PullRequest:
    request = RunRequest(
        repo=REPO,
        issue_number=ISSUE_NUMBER,
        started_at=STARTED + timedelta(days=1),
        resume=True,
    )
    return asyncio.run(run(request, services))


def pull_request_finishes(run_files: Path) -> list[Line]:
    lines = [
        json.loads(text) for text in (run_files / JOB_LIST).read_text().splitlines()
    ]
    return [
        line
        for line in lines
        if line["line"] == "finish" and line["kind"] == "pull_request"
    ]


def test_opening_the_pr_has_a_finish_with_the_pr_and_the_pushed_commit(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()

    pull_request = start_run(run_services(github, whole_run(), remote, tmp_path))

    [finish] = pull_request_finishes(tmp_path)
    handed_back = finish["handed_back"]
    assert isinstance(handed_back, dict)
    # TD-381-4.
    assert finish["count"] == 1
    assert handed_back["pull_request"] == {
        "id": pull_request.id,
        "number": pull_request.number,
        "url": pull_request.url,
    }
    # TD-527-2.
    pushed = run_git("rev-parse", RUN_BRANCH, cwd=remote).strip()
    assert handed_back["commit"] == pushed


def test_finish_of_opening_the_pr_comes_after_each_request_even_a_failed_one(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    github.broken.add("AddComment")
    watched = WatchedGitHub(github, tmp_path)

    with pytest.raises(OpenedPullRequestError):
        start_run(
            replace(
                run_services(github, whole_run(), remote, tmp_path), graphql=watched
            )
        )

    # TD-527-1: the record is written after each request the job makes was tried.
    assert watched.finishes_seen
    assert set(watched.finishes_seen) == {0}
    # TD-381-4: a job whose PR opened has its record even when a later request failed.
    assert len(pull_request_finishes(tmp_path)) == 1


def test_run_that_stopped_after_opening_its_pr_opens_no_second_pr_when_resumed(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    opened = start_run(
        replace(
            run_services(github, whole_run(), remote, tmp_path),
            graphql=WatchedGitHub(github, tmp_path),
        )
    )
    # A machine that stops just after the finish leaves the copies the run would have
    # removed next.
    shutil.rmtree(tmp_path / COPIES)
    (tmp_path / KEPT_COPIES).rename(tmp_path / COPIES)
    comments = list(github.comments[opened.id])
    roles = ScriptedQuery([])

    resumed = resume(run_services(github, roles, remote, tmp_path))

    # FR-381-2, TD-381-6: opening the PR finished, so it hands back the same PR and
    # isn't done again.
    assert len(github.pull_requests) == 1
    assert resumed == opened
    assert github.comments[opened.id] == comments
    assert len(pull_request_finishes(tmp_path)) == 1
    # FR-381-2.
    assert roles.calls == []
