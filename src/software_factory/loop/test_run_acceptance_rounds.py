from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    ACCEPTANCE_BRANCH,
    MAKEFILE_WITH_TEST,
    RUN_BRANCH,
    DocReview,
    board_status,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_acceptance_branch,
    push_files,
    push_files_to,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

TEST_FILE = "tests/needs_tiles.sh"
NEEDS_TILES = "test -f TILES.md || { echo 'TILES.md is missing'; exit 1; }\n"


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_acceptance_branch(author, {TEST_FILE: NEEDS_TILES})
    return author


def test_reviewers_get_the_names_of_the_acceptance_test_files(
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
    # TR-21.
    for reviewer in (QUALITY_REVIEWER, DOC_REVIEWER):
        for prompt in roles.prompts_of(reviewer):
            assert (
                f"<acceptance_test_files>\n- `{TEST_FILE}`\n</acceptance_test_files>"
                in prompt
            )
    # FR-603-2.
    assert board_status(github) == "In review"


def test_doc_finding_about_an_acceptance_test_is_a_finding_to_check(
    remote: Path, tmp_path: Path
) -> None:
    about_the_test: JsonValue = {
        "file": TEST_FILE,
        "line": 1,
        "label": "F9",
        "label_reason": "The test's failure message misleads a reader.",
        "mark": "to_check",
        "problem": "The failure message names no spec item the test checks.",
        "failure_case": "A reader can't tell which item failed.",
        "rewrite": "A failure message that names the spec item.",
        "rewrite_reason": "A reader can then tell which item failed.",
    }
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(DocReview(findings=[about_the_test])),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-598-1: the doc reviewer's result takes the mark, and the run treats the
    # finding as one to check (FR-30, FR-29).
    assert f"**R1-1**, from the doc reviewer, `{TEST_FILE}:1`" in comment
    assert board_status(github) == "Needs attention"


@pytest.mark.parametrize(
    "leaves_and_left",
    [
        ("echo done > report.json", "report.json"),
        # A git repo, which a plain `git clean --force` keeps.
        ("git init --quiet report.json", "report.json/"),
    ],
)
def test_acceptance_test_that_leaves_a_file_on_the_work_fails_the_check_step(
    remote: Path, author: Path, tmp_path: Path, leaves_and_left: tuple[str, str]
) -> None:
    leaves, left = leaves_and_left
    run_git("switch", "--quiet", ACCEPTANCE_BRANCH, cwd=author)
    # It leaves the file until the work has DONE.md.
    test_script = f"test -f TILES.md || exit 1\ntest -f DONE.md || {leaves}\n"
    push_files_to(author, {TEST_FILE: test_script}, ACCEPTANCE_BRANCH)
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            implementer_turn({"DONE.md": "Done\n"}, "Stop writing the report"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-108, FR-794-1: the file's run failed the check step, so it went back to the
    # implementer before any review.
    assert not roles.turns
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert "It passed. It added or changed files" in retry_prompt
    assert f"`{left}`" in retry_prompt
    # FR-109.
    branch_files = run_git("ls-tree", "-r", "--name-only", RUN_BRANCH, cwd=remote)
    assert not any(name.startswith("report.json") for name in branch_files.split())
    # FR-603-2.
    assert board_status(github) == "In review"
