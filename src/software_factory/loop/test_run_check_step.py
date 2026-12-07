from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import (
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
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from software_factory.github.fake_github import FakeGitHub
    from software_factory.loop.run import Services

# This repo's own standards plugin, which holds the doc check script.
STANDARDS_PLUGIN = Path(__file__).parents[3] / "plugins" / "standards"

# `make check` fails while BROKEN.md is there. Each test file is a shell script that the
# project's `test` target runs.
MAKEFILE = (
    "setup:\n\t@true\n\n"
    "check:\n\t@if test -f BROKEN.md; then echo 'BROKEN.md is there'; exit 1; fi\n\n"
    "test:\n\t@sh '$(FILE)'\n"
)
CHECK_FAILED = "BROKEN.md is there"

TEST_FILE = "tests/needs_tiles.sh"
NEEDS_TILES = "test -f TILES.md || { echo 'TILES.md is missing'; exit 1; }\n"


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE})
    return author


def run_services(
    github: FakeGitHub, roles: ScriptedQuery, remote: Path, home: Path
) -> Services:
    return replace(
        services(github, roles, remote, home), standards_plugin=STANDARDS_PLUGIN
    )


def roles_in_order(roles: ScriptedQuery) -> list[str]:
    return [call.role for call in roles.calls]


def reviews_after_a_retry(first: RoleTurn, retry: RoleTurn) -> ScriptedQuery:
    """The implementer's first result fails the check step, its retry passes, and the
    round's reviews find nothing."""
    return ScriptedQuery([first, retry, quality_reviewer_turn([]), doc_reviewer_turn()])


def test_failing_make_check_goes_back_to_the_implementer_before_any_review(
    remote: Path, tmp_path: Path
) -> None:
    roles = reviews_after_a_retry(
        implementer_turn({"TILES.md": "Tiles\n", "BROKEN.md": "x\n"}, "Add the tiles"),
        implementer_turn({"BROKEN.md": None}, "Remove the broken file"),
    )
    github = fake_github()

    start_run(run_services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-162, FR-163: the check step ran on the first result, and its failure went
    # back to the implementer before any reviewer started.
    assert roles_in_order(roles)[:2] == [IMPLEMENTER.name, IMPLEMENTER.name]
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert "make check" in retry_prompt
    assert CHECK_FAILED in retry_prompt
    # FR-162: the retry passed the check step, so the reviews ran and the PR opened.
    assert len(github.pull_requests) == 1
    assert board_status(github) == "In review"


def test_failing_acceptance_test_file_goes_back_to_the_implementer_before_any_review(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {TEST_FILE: NEEDS_TILES})
    roles = reviews_after_a_retry(
        implementer_turn({"NOTES.md": "Notes\n"}, "Add notes"),
        implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
    )
    github = fake_github()

    start_run(run_services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-162, FR-163.
    assert roles_in_order(roles)[:2] == [IMPLEMENTER.name, IMPLEMENTER.name]
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert TEST_FILE in retry_prompt
    assert "TILES.md is missing" in retry_prompt
    assert len(github.pull_requests) == 1
    assert board_status(github) == "In review"


def test_failing_doc_check_goes_back_to_the_implementer_before_any_review(
    remote: Path, tmp_path: Path
) -> None:
    roles = reviews_after_a_retry(
        # The doc check prints a RULE line for an ID the specs don't define.
        implementer_turn({"tiles.py": "# FR-99.\nTILES = 7\n"}, "Add the tiles"),
        implementer_turn({"tiles.py": "TILES = 7\n"}, "Cite no undefined ID"),
    )
    github = fake_github()

    start_run(run_services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-162, FR-163.
    assert roles_in_order(roles)[:2] == [IMPLEMENTER.name, IMPLEMENTER.name]
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert "tiles.py" in retry_prompt
    assert "FR-99" in retry_prompt
    assert len(github.pull_requests) == 1
    assert board_status(github) == "In review"


def test_retry_after_the_rounds_answer_gets_no_findings_and_isnt_a_round(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn(
                [finding("important", "The deal skips the last player.")]
            ),
            doc_reviewer_turn(),
            implementer_turn(
                {"TILES.md": "More tiles\n", "BROKEN.md": "x\n"}, "Deal to everyone"
            ),
            implementer_turn({"BROKEN.md": None}, "Remove the broken file"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )
    github = fake_github()

    start_run(run_services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-162, FR-440-1: the round's answer failed the check step, so the retry came
    # before the fix validator's check.
    assert roles_in_order(roles)[3:] == [
        IMPLEMENTER.name,
        IMPLEMENTER.name,
        FIX_VALIDATOR,
    ]
    [_, _, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    # FR-163: the retry gets what failed, and no findings.
    assert CHECK_FAILED in retry_prompt
    assert "The deal skips the last player." not in retry_prompt
    # FR-163: the retry isn't a round, so it gets no review.
    assert len(roles.prompts_of(QUALITY_REVIEWER)) == 1
    assert len(roles.prompts_of(DOC_REVIEWER)) == 1
    assert len(github.pull_requests) == 1


def test_check_step_that_still_fails_after_two_tries_ends_the_run(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn(
                {"TILES.md": "Tiles\n", "BROKEN.md": "x\n"}, "Add the tiles"
            ),
            implementer_turn({"TILES.md": "More tiles\n"}, "Try again"),
            implementer_turn({"TILES.md": "Still more tiles\n"}, "Try once more"),
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError):
        start_run(run_services(github, roles, remote, tmp_path / "home"))

    # FR-163, FR-164: the first result and two tries, and no review.
    assert len(roles.prompts_of(IMPLEMENTER.name)) == 3
    assert roles.prompts_of(QUALITY_REVIEWER) == []
    assert roles.prompts_of(DOC_REVIEWER) == []
    # FR-164, FR-80, FR-14: the run ends without a PR, and the issue's comment gives
    # what failed, with its output.
    assert not github.pull_requests
    assert board_status(github) == "Needs attention"
    [comment] = issue_comments(github)
    assert "make check" in comment
    assert CHECK_FAILED in comment
