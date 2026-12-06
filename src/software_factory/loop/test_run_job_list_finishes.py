"""Tests of the job list's lines for the acceptance commit, the comment check and the
fact checker."""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    MAKEFILE_WITH_TEST,
    RUN_BRANCH,
    DocReview,
    doc_reviewer_turn,
    doc_to_check,
    fake_github,
    implementer_turn,
    open_fact_check_turn,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.loop.run import Services

type Line = dict[str, JsonValue]

ACCEPTANCE_FILE = "tests/needs_tiles.sh"


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    return author


def run_services(roles: ScriptedQuery, remote: Path, tmp_path: Path) -> Services:
    return replace(
        services(fake_github(), roles, remote, tmp_path / "home"),
        job_list=tmp_path / "jobs.jsonl",
    )


def lines_of(tmp_path: Path, line: str, kind: str) -> list[Line]:
    lines = [
        json.loads(text) for text in (tmp_path / "jobs.jsonl").read_text().splitlines()
    ]
    return [each for each in lines if each["line"] == line and each["kind"] == kind]


def test_job_list_holds_the_acceptance_commit_and_the_comment_check(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {ACCEPTANCE_FILE: "test -f TILES.md\n"})
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(run_services(roles, remote, tmp_path))

    first = run_git("rev-list", "--reverse", f"main..{RUN_BRANCH}", cwd=remote)
    [admission] = lines_of(tmp_path, "finish", "admission")
    [acceptance_commit] = lines_of(tmp_path, "finish", "acceptance_commit")
    [comment_check] = lines_of(tmp_path, "finish", "comment_check")
    # TD-381-4: the admission phase's finish holds the acceptance tests it read, and
    # the acceptance commit's finish holds the run's first commit.
    assert ACCEPTANCE_FILE in json.dumps(admission["handed_back"])
    assert acceptance_commit["count"] == 1
    assert acceptance_commit["handed_back"] == {"first_commit": first.split()[0]}
    # TD-381-4: the comment check's finish holds each comment it flagged.
    assert comment_check["count"] == 1
    assert comment_check["handed_back"] == {"flagged": []}


def test_job_list_holds_the_fact_checkers_start_and_finish(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check("Is #12 open?")])),
            open_fact_check_turn("R1-1", "Read issue #12."),
        ]
    )

    start_run(run_services(roles, remote, tmp_path))

    [start] = lines_of(tmp_path, "start", "fact_checker")
    [finish] = lines_of(tmp_path, "finish", "fact_checker")
    [options] = roles.options_of(FACT_CHECKER)
    # TD-381-4.
    assert finish["count"] == 1
    assert "Read issue #12." in json.dumps(finish["handed_back"])
    # TD-381-3: the start line names the session the job starts, whose transcript a
    # resume finds by its ID, and the copy it runs in.
    assert start["count"] == 1
    assert start["session_id"] == options.session_id
    assert start["copy"] == str(options.cwd)
