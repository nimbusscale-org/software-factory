"""Tests of a run that's continued again, once an earlier fix request is on its PR."""

from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    RUN_BRANCH,
    board_status,
    fake_github,
    issue_comments,
)
from software_factory.loop.test_continued_run import (
    FIRST_FIX,
    FIRST_ID,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    finish_a_run,
    finished_run,
    resume,
    run_services,
)
from software_factory.loop.test_continued_run_pr_comment import lines_missing
from software_factory.loop.test_continued_run_stopped import (
    SECOND_FIX,
    SECOND_ID,
    stop_in_the_answer,
)
from software_factory.loop.test_continued_run_updates_pr import rejected_twice
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.loop.shared_setups import SharedSetups

THIRD_ID = "fix-request-3"
THIRD_FIX = "The scores page counts 6 tiles."
STILL_SIX = "The rules page still says 6 tiles."


def test_second_continuation_adds_its_change_and_a_comment_of_its_own(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    [opened] = github.pull_requests
    ask_for_a_fix(tmp_path, FIRST_FIX)
    resume(run_services(github, rejected_twice(), remote, tmp_path))
    ask_for_a_fix(tmp_path, SECOND_FIX)
    roles = accepted_answer(answer_turn({"RULES.md": "7 tiles\n"}), SECOND_ID)

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-15.
    for file in ("TILES.md", "RULES.md"):
        assert run_git("show", f"{RUN_BRANCH}:{file}", cwd=remote) == "7 tiles"
    [_, first, second] = github.comments[opened.id]
    # FR-744-5: each comment gives its own fix request, and its own verdict.
    assert FIRST_ID in first
    assert "Not accepted: " in first
    assert SECOND_ID in second
    assert FIRST_ID not in second
    assert "Not accepted: " not in second


def test_earlier_fix_request_to_check_is_given_with_the_one_it_took_in(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(stop_in_the_answer, tmp_path)
    ask_for_a_fix(tmp_path, SECOND_FIX)
    rejected = ScriptedQuery(
        [
            answer_turn({"TILES.md": "7 tiles\n"}),
            fix_validator_turn({SECOND_ID: STILL_SIX}),
            answer_turn({}),
            fix_validator_turn({SECOND_ID: STILL_SIX}),
        ]
    )
    resume(run_services(github, rejected, remote, tmp_path))
    ask_for_a_fix(tmp_path, THIRD_FIX)
    roles = accepted_answer(answer_turn({"SCORES.md": "7 tiles\n"}), THIRD_ID)

    resume(run_services(github, roles, remote, tmp_path))

    comment = issue_comments(github)[-1]
    # FR-744-6, FR-76.
    assert f"**{SECOND_ID}**" in comment
    assert f"What to check: {STILL_SIX}" in comment
    # FR-744-22: the one it took in is part of it.
    assert lines_missing(FIRST_FIX, comment) == []
    assert lines_missing(SECOND_FIX, comment) == []
    assert THIRD_ID not in comment


def test_answer_that_isnt_accepted_stops_the_pr_from_merging_on_its_own(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    github.requires_merge_queue = True
    finish_a_run(github, author, remote, tmp_path)
    [opened] = github.pull_requests
    assert opened.auto_merge
    ask_for_a_fix(tmp_path, FIRST_FIX)

    resume(run_services(github, rejected_twice(), remote, tmp_path))

    # FR-744-6, FR-29.
    assert board_status(github) == "Needs attention"
    # FR-758-1.
    assert not opened.auto_merge
