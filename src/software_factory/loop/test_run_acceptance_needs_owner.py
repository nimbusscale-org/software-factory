from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import (
    MAKEFILE_WITH_TEST,
    board_status,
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

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage, RoleTurn

TEST_FILE = "tests/needs_tiles.sh"


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_acceptance_branch(author, {TEST_FILE: "test -f TILES.md\n"})
    return author


def thinks_wrong(turn: RoleTurn, wrong: JsonValue) -> RoleTurn:
    """The implementer's turn, with `wrong` as an acceptance test it thinks is wrong."""

    def play(cwd: Path) -> list[RawMessage]:
        messages = turn.play(cwd)
        for message in messages:
            result = message.get("structured_output")
            if isinstance(result, dict):
                result["wrong_acceptance_tests"] = [wrong]
        return messages

    return replace(turn, play=play)


def test_run_whose_implementer_changed_an_acceptance_test_file_needs_the_owner(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn(
                {"TILES.md": "Tiles\n", TEST_FILE: "exit 0\n"}, "Add the tiles"
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-119: the test file passes and no review found anything, but the implementer
    # changed the file.
    assert board_status(github) == "Needs attention"


def test_run_whose_implementer_thinks_an_acceptance_test_is_wrong_needs_the_owner(
    remote: Path, tmp_path: Path
) -> None:
    wrong: JsonValue = {
        "file": TEST_FILE,
        "test": "needs_tiles",
        "reason": "FR-3 names no file of tiles.",
    }
    roles = ScriptedQuery(
        [
            thinks_wrong(
                implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"), wrong
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-120: the test file passes and no review found anything, but the implementer
    # thinks a test in it is wrong.
    assert board_status(github) == "Needs attention"
