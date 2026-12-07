"""Tests of the record in the run folder of how a run ended."""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.github.pull_request import OpenedPullRequestError
from software_factory.loop.admission import RunRefusedError
from software_factory.loop.conftest import (
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_settings,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

STOPPED_REASON = "`make check` printed: make: uv: No such file or directory."


def read_record(path: Path) -> dict[str, JsonValue]:
    record = json.loads(path.read_text())
    assert isinstance(record, dict)
    return record


def got_through(record: dict[str, JsonValue]) -> list[bool]:
    changes = record["github_changes"]
    assert isinstance(changes, list)
    flags: list[bool] = []
    for change in changes:
        assert isinstance(change, dict)
        assert isinstance(change["change"], str)
        assert change["change"]
        flag = change["got_through"]
        assert isinstance(flag, bool)
        flags.append(flag)
    return flags


def test_run_that_opens_its_pr_records_it(remote: Path, tmp_path: Path) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    record_path = tmp_path / "run-end.json"
    run_services = replace(
        services(fake_github(), roles, remote, tmp_path / "home"), run_end=record_path
    )

    pull_request = start_run(run_services)

    record = read_record(record_path)
    # FR-429-2.
    assert record["outcome"] == "opened_pr"
    assert record["pull_request"] == pull_request.url
    flags = got_through(record)
    assert flags
    assert all(flags)


def test_run_whose_pr_comment_fails_records_the_failed_change(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()
    github.broken.add("AddComment")
    record_path = tmp_path / "run-end.json"
    run_services = replace(
        services(github, roles, remote, tmp_path / "home"), run_end=record_path
    )

    with pytest.raises(OpenedPullRequestError):
        start_run(run_services)

    record = read_record(record_path)
    # FR-429-2.
    assert record["outcome"] == "opened_pr"
    assert isinstance(record["pull_request"], str)
    flags = got_through(record)
    assert False in flags
    assert True in flags


def test_run_that_ends_without_a_pr_records_why(remote: Path, tmp_path: Path) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn(
                {"TILES.md": "Half the tiles\n"}, "Stop", stopped=STOPPED_REASON
            )
        ]
    )
    record_path = tmp_path / "run-end.json"
    run_services = replace(
        services(fake_github(), roles, remote, tmp_path / "home"), run_end=record_path
    )

    with pytest.raises(RunEndedError):
        start_run(run_services)

    record = read_record(record_path)
    # FR-429-2.
    assert record["outcome"] == "ended_without_pr"
    reason = record["reason"]
    assert isinstance(reason, str)
    assert STOPPED_REASON in reason
    assert record["pull_request"] is None
    flags = got_through(record)
    assert flags
    assert all(flags)


def test_run_whose_issue_comment_fails_records_the_failed_change(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery([implementer_turn({}, "Nothing")])
    github = fake_github()
    github.broken.add("AddComment")
    record_path = tmp_path / "run-end.json"
    run_services = replace(
        services(github, roles, remote, tmp_path / "home"), run_end=record_path
    )

    with pytest.raises(RunEndedError):
        start_run(run_services)

    record = read_record(record_path)
    # FR-429-2: the comment didn't get through, and the move on the board did.
    assert record["outcome"] == "ended_without_pr"
    assert sorted(got_through(record)) == [False, True]


def test_refused_run_records_why(remote: Path, author: Path, tmp_path: Path) -> None:
    push_settings(author, "turn_cap = 2\n")
    record_path = tmp_path / "run-end.json"
    run_services = replace(
        services(fake_github(), ScriptedQuery([]), remote, tmp_path / "home"),
        run_end=record_path,
    )

    with pytest.raises(RunRefusedError):
        start_run(run_services)

    record = read_record(record_path)
    # FR-429-2.
    assert record["outcome"] == "refused"
    reason = record["reason"]
    assert isinstance(reason, str)
    assert "turn_cap: Extra inputs are not permitted" in reason
    assert record["pull_request"] is None
    # FR-429-2: a refused run makes no change on GitHub.
    assert got_through(record) == []
