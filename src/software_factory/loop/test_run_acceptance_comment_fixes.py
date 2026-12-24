from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    PASSING_MAKEFILE,
    RUN_BRANCH,
    board_status,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    issue_comments,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn

if TYPE_CHECKING:
    from pathlib import Path


CHANGED = (
    "## Acceptance test files the implementer changed, which the workflow put back"
)
PUT_BACK = "the run put each one back as it last took the file in"
# Each acceptance test fails until the work adds TILES.md.
MAKEFILE = PASSING_MAKEFILE.replace("test:\n\t@true", "test:\n\t@test -f TILES.md")
# Defines the items the acceptance tests cite, so the run's doc check passes.
SPEC = (
    "# Functional spec\n\n## F-SEC-1. Tiles\n\n"
    "**FR-3.** The game shall have tiles.\n\n"
    "**FR-26.** The game shall show its tiles.\n"
)

TILES_TEST = "tests/test_tiles.py"
TILES = (
    'def test_tiles():\n    # FR-3.\n    assert "Tiles" in open("TILES.md").read()\n'
)
TILES_FIXED = TILES.replace("# FR-3.", "# FR-26.")
TILES_WEAKER = TILES_FIXED.replace('assert "Tiles" in', "assert")

MORE_TEST = "tests/test_more_tiles.py"
MORE = 'def test_more_tiles():\n    # FR-3.\n    assert open("TILES.md").read()\n'
MORE_FIXED = MORE.replace("# FR-3.", "# FR-26.")


def put_back_list(comment: str) -> str:
    """The text of the PR comment's list of acceptance test files put back."""
    assert CHANGED in comment
    return comment.split(CHANGED, 1)[1].split("\n## ", 1)[0].strip()


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE, "docs/functional-spec.md": SPEC})
    push_acceptance_branch(author, {TILES_TEST: TILES, MORE_TEST: MORE})
    return author


def at_tip(remote: Path, file: str) -> str:
    return run_git("show", f"{RUN_BRANCH}:{file}", cwd=remote) + "\n"


def test_run_that_ends_without_a_pr_lists_only_the_files_it_put_back(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn(
                {
                    "TILES.md": "Tiles\n",
                    TILES_TEST: TILES_WEAKER,
                    MORE_TEST: MORE_FIXED,
                },
                "Add the tiles",
                stopped="`make check` failed to run.",
            )
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError):
        start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-597-1: the changes no result holds are checked too.
    assert at_tip(remote, TILES_TEST) == TILES
    assert at_tip(remote, MORE_TEST) == MORE_FIXED
    [comment] = issue_comments(github)
    # FR-597-4.
    assert f"{PUT_BACK}: `{TILES_TEST}`." in comment
    assert f"`{MORE_TEST}`" not in comment


def test_run_that_ends_without_a_pr_after_a_comment_fix_lists_no_file(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn(
                {"TILES.md": "Tiles\n", MORE_TEST: MORE_FIXED},
                "Add the tiles",
                stopped="`make check` failed to run.",
            )
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError):
        start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-597-1.
    assert at_tip(remote, MORE_TEST) == MORE_FIXED
    [comment] = issue_comments(github)
    # FR-597-4: the factory put back no file.
    assert PUT_BACK not in comment
    assert f"`{MORE_TEST}`" not in comment


def test_later_change_to_an_acceptance_tests_code_puts_back_its_comment_fix_too(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn(
                {"TILES.md": "Tiles\n", TILES_TEST: TILES_FIXED, MORE_TEST: MORE_FIXED},
                "Add the tiles",
            ),
            quality_reviewer_turn([finding("important", "Too few tiles.")]),
            doc_reviewer_turn(),
            implementer_turn(
                {"TILES.md": "More tiles\n", TILES_TEST: TILES_WEAKER},
                "Add more tiles",
            ),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-597-1: the whole file goes back, its comment fix too.
    assert at_tip(remote, TILES_TEST) == TILES
    assert at_tip(remote, MORE_TEST) == MORE_FIXED
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-597-3.
    assert put_back_list(comment) == f"- `{TILES_TEST}`"
    # FR-597-2.
    assert board_status(github) == "Needs attention"
