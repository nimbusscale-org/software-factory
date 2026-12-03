from typing import TYPE_CHECKING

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
from software_factory.loop.test_run_acceptance_needs_owner import thinks_wrong
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

TEST_FILE = "tests/needs_tiles.sh"
NEEDS_TILES = "test -f TILES.md || { echo 'TILES.md is missing'; exit 1; }\n"


def test_acceptance_test_the_implementer_thinks_is_wrong_still_fails_the_check_step(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_acceptance_branch(author, {TEST_FILE: NEEDS_TILES})
    wrong: JsonValue = {
        "file": TEST_FILE,
        "test": "needs_tiles",
        "reason": "The issue names no file of tiles.",
    }
    roles = ScriptedQuery(
        [
            thinks_wrong(implementer_turn({"NOTES.md": "Notes\n"}, "Add notes"), wrong),
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-163.
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert "TILES.md is missing" in retry_prompt


def test_doc_check_line_only_worth_a_look_passes_the_check_step(
    remote: Path, tmp_path: Path
) -> None:
    # A spec line with a history word, which the doc check reports as only worth a
    # look.
    spec = "# Functional spec\n\n## F-SEC-1. Tiles\n\nThe tile count was settled.\n"
    roles = ScriptedQuery(
        [
            implementer_turn({"docs/functional-spec.md": spec}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-164: the reviews ran on the first result, with no try.
    assert not roles.turns
    assert len(roles.prompts_of(IMPLEMENTER.name)) == 1
    assert len(github.pull_requests) == 1
