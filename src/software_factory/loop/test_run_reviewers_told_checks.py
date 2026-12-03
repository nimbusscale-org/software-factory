from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import (
    MAKEFILE_WITH_TEST,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

TEST_FILE = "tests/needs_tiles.sh"


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_acceptance_branch(author, {TEST_FILE: "test -f TILES.md\n"})
    return author


def test_each_reviewer_in_a_run_is_told_the_checks_passed(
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

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    for reviewer in (QUALITY_REVIEWER, DOC_REVIEWER):
        [prompt] = roles.prompts_of(reviewer)
        # TR-21: the reviewer is told that `make check`, the acceptance test files
        # and the doc check passed on the work.
        assert "make check" in prompt
        assert "doc check" in prompt.lower()
        assert "passed" in prompt
        assert TEST_FILE in prompt
