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
    finding,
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
# make's own exit code, which is 2 whenever a recipe fails.
FAILED_IN_MAKE = "It failed with exit code 2."
FAILING = "## Acceptance test files that fail"


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_acceptance_branch(author, {TEST_FILE: NEEDS_TILES})
    return author


def test_failing_acceptance_test_goes_to_the_implementer_and_keeps_the_rounds_going(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"NOTES.md": "Notes\n"}, "Add notes"),
            quality_reviewer_turn([finding("nit", "A name could be clearer.")]),
            doc_reviewer_turn(),
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"), rounds=3)

    # FR-103: round 1 had no important finding, but its test file failed. Round 2
    # had neither, so it was the last of the 3.
    assert not roles.turns
    [_, answer_prompt] = roles.prompts_of(IMPLEMENTER.name)
    # FR-70.
    assert f"### `{TEST_FILE}`\n\n{FAILED_IN_MAKE}" in answer_prompt
    assert "TILES.md is missing" in answer_prompt
    # FR-106.
    assert "A name could be clearer." not in answer_prompt
    # TR-21: each reviewer gets the names of the acceptance test files.
    for reviewer in (QUALITY_REVIEWER, DOC_REVIEWER):
        for prompt in roles.prompts_of(reviewer):
            assert (
                f"<acceptance_test_files>\n- `{TEST_FILE}`\n</acceptance_test_files>"
                in prompt
            )
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-75.
    assert f"{FAILING}\n\nNone.\n" in comment
    # FR-104.
    assert board_status(github) == "In review"


def test_acceptance_test_that_still_fails_after_the_last_round_needs_the_owner(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"NOTES.md": "Notes\n"}, "Add notes"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            implementer_turn({"NOTES.md": "More notes\n"}, "Add more notes"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            implementer_turn({"NOTES.md": "Still more\n"}, "Add still more"),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"), rounds=2)

    # FR-103, FR-70: the file failed in both rounds, so each one gave it to the
    # implementer.
    assert not roles.turns
    for answer_prompt in roles.prompts_of(IMPLEMENTER.name)[1:]:
        assert "TILES.md is missing" in answer_prompt
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-75.
    assert f"{FAILING}\n\n- `{TEST_FILE}`: {FAILED_IN_MAKE}" in comment
    assert "  TILES.md is missing\n" in comment
    # FR-105.
    assert board_status(github) == "Needs attention"


def test_doc_finding_about_an_acceptance_test_is_a_finding_to_check(
    remote: Path, tmp_path: Path
) -> None:
    about_the_test: JsonValue = {
        "file": TEST_FILE,
        "line": 1,
        "label": "N7",
        "label_reason": "The comment names no rule.",
        "mark": "to_check",
        "problem": "The test names no rule it checks.",
        "failure_case": "A reader can't tell which item the test checks.",
        "rewrite": "A comment above the asserts that names the rule.",
        "rewrite_reason": "A reader can then tell which item the test checks.",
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
    # FR-71: the doc reviewer's result takes the mark, and the run treats the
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
def test_acceptance_test_that_leaves_a_file_on_the_work_fails_and_the_rounds_go_on(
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
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            implementer_turn({"DONE.md": "Done\n"}, "Stop writing the report"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"), rounds=3)

    # Bug: a test that left a file on the implementer's work ended the run without a
    # PR, and the file was committed with the work.
    assert not roles.turns
    [_, answer_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert "Its tests passed. It added or changed files" in answer_prompt
    assert f"`{left}`" in answer_prompt
    branch_files = run_git("ls-tree", "-r", "--name-only", RUN_BRANCH, cwd=remote)
    assert not any(name.startswith("report.json") for name in branch_files.split())
    # FR-104.
    assert board_status(github) == "In review"
