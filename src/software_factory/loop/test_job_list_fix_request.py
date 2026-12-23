"""Tests of the fix request that each line of a job in the job list names, or none for
the issue's work."""

import asyncio
import json
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from software_factory.github.fake_github import REPO
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    STARTED,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError, RunRequest, run
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.loop.run import Services

type Line = dict[str, JsonValue]

JOB_LIST = "jobs.jsonl"
FIX_REQUEST = "fix-request-1"


def run_services(
    github: FakeGitHub, roles: ScriptedQuery, remote: Path, tmp_path: Path
) -> Services:
    return replace(
        services(github, roles, remote, tmp_path / "copies"),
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


def job_lines(tmp_path: Path) -> list[Line]:
    return [json.loads(text) for text in (tmp_path / JOB_LIST).read_text().splitlines()]


def test_jobs_of_the_issues_work_name_no_fix_request(
    remote: Path, tmp_path: Path
) -> None:
    start_run(run_services(fake_github(), whole_run(), remote, tmp_path))

    lines = [
        line for line in job_lines(tmp_path) if line["line"] in {"start", "finish"}
    ]
    assert {line["line"] for line in lines} == {"start", "finish"}
    # TD-527-3: a job's record is found by the continuation it's part of, if any, so
    # each line names its fix request, or none.
    assert [line for line in lines if line.get("fix_request", "missing")] == []


def test_resumed_run_counts_a_fix_requests_jobs_apart_from_the_issues_work(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    failed = RoleTurn(
        IMPLEMENTER.name,
        lambda _: [result_message(is_error=True, result="API Error: 500")],
    )
    with pytest.raises(RunEndedError):
        start_run(run_services(github, ScriptedQuery([failed]), remote, tmp_path))
    fix_request_lines: list[Line] = [
        {
            "line": "start",
            "kind": "implementer",
            "count": 1,
            "fix_request": FIX_REQUEST,
            "session_id": "fix-request-session",
            "copy": str(tmp_path / "copies" / "working-copy" / REPO.name),
        },
        {
            "line": "finish",
            "kind": "implementer",
            "count": 1,
            "fix_request": FIX_REQUEST,
            "handed_back": {},
        },
    ]
    with (tmp_path / JOB_LIST).open("a") as job_list:
        job_list.writelines(json.dumps(line) + "\n" for line in fix_request_lines)
    roles = whole_run()
    request = RunRequest(
        repo=REPO,
        issue_number=ISSUE_NUMBER,
        started_at=STARTED + timedelta(days=1),
        resume=True,
    )

    asyncio.run(run(request, run_services(github, roles, remote, tmp_path)))

    # FR-381-2: the issue's first implementer job didn't finish, so it's carried on,
    # though the fix request's first implementer job has a finish.
    assert len(roles.options_of(IMPLEMENTER.name)) == 1
    finishes = [
        (line["fix_request"], line["count"])
        for line in job_lines(tmp_path)
        if line["line"] == "finish" and line["kind"] == "implementer"
    ]
    # TD-527-3: each kind of job is counted apart for each fix request.
    assert finishes == [(FIX_REQUEST, 1), (None, 1)]
