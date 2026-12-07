"""Tests of which role's user runs each command of the project's in a run, with the fake
role users, which write each command they run to a log."""

import shlex
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    MAKEFILE_WITH_TEST,
    STANDARDS_PLUGIN,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def ran_as(log: Path) -> set[tuple[str, str]]:
    """Each role user in the log, with the command it ran, such as `make setup` or
    `git commit`, without the options the workflow gives make, git and the doc check,
    and without the `timeout` the workflow runs a command under."""
    ran = set()
    for line in log.read_text().splitlines():
        user, command = line.split("\t")
        words = shlex.split(command)
        if words[0] == "timeout":
            # Its options, then the time limit.
            words = words[3:]
        if words[0] == "python3":
            words = words[:2]
        if words[0] == "git":
            while words[1] == "-c":
                del words[1:3]
            words = words[:2]
        ran.add((user, " ".join(words)))
    return ran


def test_project_code_runs_as_the_user_of_the_role_whose_copy_it_runs_in(
    remote: Path, author: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "as-role.log"
    monkeypatch.setenv("FAKE_AS_ROLE_LOG", str(log))
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_acceptance_branch(author, {"tests/test_tiles.sh": "test -f TILES.md\n"})
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    ran = ran_as(log)
    # TD-33.
    assert {
        ("implementer", "make setup"),
        ("implementer", "make check"),
        ("implementer", "make test FILE=tests/test_tiles.sh"),
        (
            "implementer",
            f"python3 {STANDARDS_PLUGIN / 'skills/standards/check_docs.py'}",
        ),
        (
            "implementer",
            f"python3 {STANDARDS_PLUGIN / 'skills/standards/check_tests.py'}",
        ),
        ("implementer", "git commit"),
        ("quality-reviewer", "make setup"),
    } <= ran
    assert {command for _, command in ran if command.startswith("make ")} == {
        "make setup",
        "make check",
        "make test FILE=tests/test_tiles.sh",
        (
            "make --print-data-base"
            " --eval=.software-factory-probe: ; .software-factory-probe"
        ),
    }
    assert {user for user, command in ran if command.startswith("make ")} == {
        "implementer",
        "quality-reviewer",
    }
