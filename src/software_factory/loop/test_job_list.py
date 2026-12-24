"""Tests of the job list in the run folder: what each job of a run handed back, and each
new session a role's job started."""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    IMPLEMENTER_SESSION,
    RUN_BRANCH,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.job_list import JobList, resumed_job_list
from software_factory.loop.run import RunEndedError
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.loop.run import Services

type Line = dict[str, JsonValue]

JOB_LIST = "jobs.jsonl"


def run_services(roles: ScriptedQuery, remote: Path, tmp_path: Path) -> Services:
    return replace(
        services(fake_github(), roles, remote, tmp_path / "home"),
        job_list=tmp_path / JOB_LIST,
    )


def job_lines(tmp_path: Path) -> list[Line]:
    lines: list[Line] = []
    for text in (tmp_path / JOB_LIST).read_text().splitlines():
        line = json.loads(text)
        assert isinstance(line, dict)
        lines.append(line)
    return lines


def lines_of(lines: list[Line], line: str, kind: str) -> list[Line]:
    return [each for each in lines if each["line"] == line and each["kind"] == kind]


def handed_back(finish: Line) -> str:
    """What the finish says its job handed back, as JSON text."""
    return json.dumps(finish["handed_back"])


def commit_of(remote: Path, subject: str) -> str:
    """The commit on the run branch whose message is `subject`."""
    log = run_git("log", "--format=%H %s", RUN_BRANCH, cwd=remote)
    [commit] = [
        line.split(" ", 1)[0] for line in log.splitlines() if line.endswith(subject)
    ]
    return commit


def test_job_list_of_a_run_that_opens_its_pr(remote: Path, tmp_path: Path) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(run_services(roles, remote, tmp_path))

    lines = job_lines(tmp_path)
    # FR-381-3: the first line names the run branch, which a resume carries on.
    assert lines[0] == {"line": "run_branch", "run_branch": RUN_BRANCH}
    for kind, role in [
        ("implementer", IMPLEMENTER.name),
        ("quality_reviewer", QUALITY_REVIEWER),
        ("doc_reviewer", DOC_REVIEWER),
    ]:
        [start] = lines_of(lines, "start", kind)
        [options] = roles.options_of(role)
        # TD-381-3: a role's new session is recorded with the ID the workflow gave it,
        # and the folder it works in, so a resume can find its transcript.
        assert start["count"] == 1
        assert options.session_id is not None
        assert start["session_id"] == options.session_id
        assert start["copy"] == str(options.cwd)
        [finish] = lines_of(lines, "finish", kind)
        # TD-381-4.
        assert finish["count"] == 1
        assert lines.index(start) < lines.index(finish)
    for kind in ["admission", "factory_label", "issue_move", "check_step"]:
        # TD-381-4.
        assert [f["count"] for f in lines_of(lines, "finish", kind)] == [1]
    [admission] = lines_of(lines, "finish", "admission")
    [implementer] = lines_of(lines, "finish", "implementer")
    [quality_review] = lines_of(lines, "finish", "quality_reviewer")
    # TD-381-4: each finish holds what its job handed back.
    assert "The game needs tiles." in handed_back(admission)
    assert "Adds the tiles." in handed_back(implementer)
    assert commit_of(remote, "Add the tiles") in handed_back(implementer)
    assert "0 findings, and 0 dropped." in handed_back(quality_review)


def test_job_list_counts_each_job_of_a_kind(remote: Path, tmp_path: Path) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn(
                [finding("important", "The deal skips the last player.")]
            ),
            doc_reviewer_turn(),
            implementer_turn({"RULES.md": "Rules\n"}, "Deal to every player"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )

    start_run(run_services(roles, remote, tmp_path))

    lines = job_lines(tmp_path)
    finishes = lines_of(lines, "finish", "implementer")
    # TD-381-4: the implementer's answer to the round has a finish of its own.
    assert [f["count"] for f in finishes] == [1, 2]
    starts = lines_of(lines, "start", "implementer")
    assert [s["count"] for s in starts] == [1, 2]
    # TD-3: the answer resumes the implementer's session.
    assert starts[1]["session_id"] == IMPLEMENTER_SESSION
    # TD-381-4.
    assert commit_of(remote, "Deal to every player") in handed_back(finishes[1])
    [start] = lines_of(lines, "start", "fix_validator")
    [options] = roles.options_of(FIX_VALIDATOR)
    # TD-381-3.
    assert start["session_id"] == options.session_id
    # TD-381-4.
    assert [f["count"] for f in lines_of(lines, "finish", "fix_validator")] == [1]


def test_job_list_of_a_job_that_stops_has_its_start_and_no_finish(
    remote: Path, tmp_path: Path
) -> None:
    failed = RoleTurn(
        IMPLEMENTER.name,
        lambda _: [result_message(is_error=True, result="API Error: 500")],
    )
    roles = ScriptedQuery([failed])

    with pytest.raises(RunEndedError):
        start_run(run_services(roles, remote, tmp_path))

    lines = job_lines(tmp_path)
    # TD-381-4: only a job that finishes gets a finish.
    assert len(lines_of(lines, "finish", "admission")) == 1
    [start] = lines_of(lines, "start", "implementer")
    [options] = roles.options_of(IMPLEMENTER.name)
    # TD-381-3.
    assert start["session_id"] == options.session_id
    # TD-381-4: only a job that finishes gets a finish.
    assert lines_of(lines, "finish", "implementer") == []
    assert lines_of(lines, "finish", "check_step") == []


def test_each_fix_requests_jobs_are_counted_and_found_apart(tmp_path: Path) -> None:
    path = tmp_path / JOB_LIST
    jobs = JobList(path)
    jobs.run_branch(RUN_BRANCH)
    fix_requests = [None, "fix-request-1", "fix-request-2"]
    for fix_request in fix_requests:
        jobs.fix_request = fix_request
        jobs.finished("check_step", {"for": fix_request})

    finishes = lines_of(job_lines(tmp_path), "finish", "check_step")
    # TD-527-3: a job's place is among the jobs of its kind in its continuation, which
    # the line names by its fix request.
    assert [(f["fix_request"], f["count"]) for f in finishes] == [
        (fix_request, 1) for fix_request in fix_requests
    ]
    resumed = resumed_job_list(path)
    for fix_request in fix_requests:
        resumed.fix_request = fix_request
        # TD-527-3: a job's record is found by the continuation it's part of, if any.
        assert resumed.next_job("check_step").handed_back == {"for": fix_request}
        assert resumed.next_job("check_step").handed_back is None
