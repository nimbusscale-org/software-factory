"""Tests of the board, the issue and the merge queue once a continuation has brought the
run's PR up to date."""

from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import (
    MAKEFILE_WITH_TEST,
    board_status,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    issue_comments,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    start_run,
)
from software_factory.loop.test_continued_run import (
    FIRST_FIX,
    FIRST_ID,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    finished_run,
    resume,
    run_services,
)
from software_factory.loop.test_continued_run_fix_check_changes import fails
from software_factory.loop.test_continued_run_stopped import SECOND_FIX, SECOND_ID
from software_factory.loop.test_continued_run_updates_pr import (
    STILL_SIX,
    continue_run,
    recording,
    rejected_twice,
    with_fields,
)
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub, FakePullRequest
    from software_factory.loop.shared_setups import SharedSetups

TEST_FILE = "tests/needs_tiles.sh"
MAY_REFUSE = "The scores service may refuse a deal of 7."


def ready_to_continue(github: FakeGitHub, tmp_path: Path, text: str) -> FakePullRequest:
    """Asks for a fix of the run whose PR is the only one on `github`, and hands back
    the PR, which the merge queue doesn't have."""
    github.requires_merge_queue = True
    [opened] = github.pull_requests
    opened.auto_merge = opened.in_merge_queue = False
    ask_for_a_fix(tmp_path, text)
    return opened


def test_clean_pr_goes_to_the_merge_queue_with_nothing_for_the_owner(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    opened = ready_to_continue(github, tmp_path, FIRST_FIX)
    comments = issue_comments(github)[:]
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    continue_run(recording(github, roles, remote, tmp_path))

    # FR-744-6, FR-603-2.
    assert board_status(github) == "In review"
    # FR-744-6, FR-590-1.
    assert opened.auto_merge
    # FR-744-6, FR-76, FR-590-5.
    assert issue_comments(github) == comments


def test_finding_to_check_from_the_round_still_needs_the_owner(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    whole_run = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([finding("to_check", MAY_REFUSE)]),
            doc_reviewer_turn(),
        ]
    )
    start_run(run_services(github, whole_run, remote, tmp_path))
    opened = ready_to_continue(github, tmp_path, FIRST_FIX)
    comments = issue_comments(github)[:]
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    pull_request = continue_run(recording(github, roles, remote, tmp_path))

    # FR-744-6, FR-29.
    assert board_status(github) == "Needs attention"
    [comment] = issue_comments(github)[len(comments) :]
    # FR-744-6, FR-76.
    assert pull_request.url in comment
    assert "R1-1" in comment
    assert MAY_REFUSE in comment
    # The fix validator accepted the answer to the fix request.
    assert FIRST_ID not in comment
    # FR-744-6, FR-590-1.
    assert not opened.auto_merge


def test_fix_request_whose_answer_isnt_accepted_is_a_finding_to_check(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    opened = ready_to_continue(github, tmp_path, FIRST_FIX)
    comments = issue_comments(github)[:]

    pull_request = continue_run(recording(github, rejected_twice(), remote, tmp_path))

    # FR-744-6, FR-29.
    assert board_status(github) == "Needs attention"
    [comment] = issue_comments(github)[len(comments) :]
    # FR-744-6, FR-76.
    assert pull_request.url in comment
    assert FIRST_ID in comment
    assert [line for line in FIRST_FIX.splitlines() if line not in comment] == []
    # FR-744-6, FR-590-1.
    assert not opened.auto_merge


def test_earlier_fix_request_on_the_pr_with_no_accepted_answer_still_counts(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    continue_run(recording(github, rejected_twice(), remote, tmp_path))
    opened = ready_to_continue(github, tmp_path, SECOND_FIX)
    comments = issue_comments(github)[:]
    roles = accepted_answer(answer_turn({"RULES.md": "7 tiles\n"}), SECOND_ID)

    continue_run(recording(github, roles, remote, tmp_path))

    # FR-744-6, FR-29: by all the run has, not only its newest fix request.
    assert board_status(github) == "Needs attention"
    [comment] = issue_comments(github)[len(comments) :]
    # FR-744-6, FR-76.
    assert FIRST_ID in comment
    assert SECOND_ID not in comment
    # FR-744-6, FR-590-1.
    assert not opened.auto_merge


def test_earlier_fix_request_the_newest_one_took_in_doesnt_count(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    # Stops after the fix validator gave the fix request back.
    stopped = ScriptedQuery(
        [
            answer_turn({"TILES.md": "6 or 7 tiles\n"}),
            fix_validator_turn({FIRST_ID: STILL_SIX}),
            fails(IMPLEMENTER.name),
        ]
    )
    resume(run_services(github, stopped, remote, tmp_path))
    opened = ready_to_continue(github, tmp_path, SECOND_FIX)
    comments = issue_comments(github)[:]
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}), SECOND_ID)

    continue_run(recording(github, roles, remote, tmp_path))

    # FR-744-6, FR-603-2: the answer to the newest one answers the earlier one too
    # (FR-744-22).
    assert board_status(github) == "In review"
    assert issue_comments(github) == comments
    # FR-744-6, FR-590-1.
    assert opened.auto_merge


@pytest.mark.parametrize("wrong", [False, True], ids=["put back", "thought wrong"])
def test_acceptance_test_left_for_the_owner_needs_the_owner(
    author: Path, remote: Path, tmp_path: Path, *, wrong: bool
) -> None:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_acceptance_branch(author, {TEST_FILE: "test -e TILES.md\n"})
    github = fake_github()
    changed: dict[str, str | None] = {} if wrong else {TEST_FILE: "true\n"}
    whole_run = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n", **changed}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    start_run(run_services(github, whole_run, remote, tmp_path))
    opened = ready_to_continue(github, tmp_path, FIRST_FIX)
    thought_wrong: list[JsonValue] = [
        {"file": TEST_FILE, "test": "needs_tiles", "reason": "FR-0-1 names no file."}
    ]
    answer = with_fields(
        answer_turn({"TILES.md": "7 tiles\n"}),
        {"wrong_acceptance_tests": thought_wrong if wrong else []},
    )

    continue_run(recording(github, accepted_answer(answer), remote, tmp_path))

    # FR-744-6, FR-597-2, FR-120: by the file the issue's work changed, or by the
    # implementer's last result.
    assert board_status(github) == "Needs attention"
    # FR-744-6, FR-590-1.
    assert not opened.auto_merge


def test_what_the_last_result_leaves_goes_to_the_owner(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    opened = ready_to_continue(github, tmp_path, FIRST_FIX)
    comments = issue_comments(github)[:]
    decision, criterion = "A deal is 7 tiles.", "The game has tiles."
    left: dict[str, JsonValue] = {
        "missing_reasons": [{"decision": decision, "suggested_reason": None}],
        "unmet_criteria": [
            {"criterion": criterion, "reason": "No test can show a tile."}
        ],
    }
    answer = with_fields(answer_turn({"TILES.md": "7 tiles\n"}), left)

    pull_request = continue_run(
        recording(github, accepted_answer(answer), remote, tmp_path)
    )

    # FR-744-6, FR-603-3.
    assert board_status(github) == "Needs attention"
    [comment] = issue_comments(github)[len(comments) :]
    # FR-744-6, FR-590-5.
    assert pull_request.url in comment
    assert decision in comment
    assert criterion in comment
    # FR-744-4, FR-603-1.
    assert opened.body.startswith("Part of #7\n")
    # FR-744-6, FR-590-1: what's left for the owner doesn't hold the merge up.
    assert opened.auto_merge
