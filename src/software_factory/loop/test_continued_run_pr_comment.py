"""Tests of the comment a continuation posts on the run's PR."""

from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    MAKEFILE_WITH_TEST,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_acceptance_branch,
    push_files,
    push_settings,
    quality_reviewer_turn,
    start_run,
)
from software_factory.loop.test_continued_run import (
    FIRST_FIX,
    FIRST_ID,
    HOW_FIXED,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    finished_run,
    resume,
    run_services,
)
from software_factory.loop.test_continued_run_fix_check_changes import fails
from software_factory.loop.test_continued_run_stopped import (
    SECOND_FIX,
    SECOND_ID,
    stop_in_the_answer,
)
from software_factory.loop.test_continued_run_updates_pr import (
    STILL_SIX,
    STILL_SIX_AGAIN,
    continue_run,
    recording,
    rejected_twice,
)
from software_factory.loop.test_run_fix_checks import ACCEPTED, fix_validator_turn
from software_factory.loop.test_turn_budgets import with_replies
from software_factory.roles.agent_list import recorded_entries
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.loop.run import Services
    from software_factory.loop.shared_setups import SharedSetups

FIRST_TEST = "tests/first.sh"
SECOND_TEST = "tests/second.sh"
PAST_BUDGET = "past its turn budget"


def new_comment(github: FakeGitHub) -> str:
    """The one comment on the run's PR after the one the run posted as it opened."""
    [opened] = github.pull_requests
    [_, comment] = github.comments[opened.id]
    return comment


def lines_missing(text: str, comment: str) -> list[str]:
    """Each line of `text` that `comment` doesn't have, whatever sets it apart."""
    return [line for line in text.splitlines() if line not in comment]


def test_comment_gives_the_fix_request_the_fix_and_the_accepting_verdict(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    [opened] = github.pull_requests
    [first_comment] = github.comments[opened.id]
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    continue_run(recording(github, roles, remote, tmp_path))

    comment = new_comment(github)
    # FR-744-5.
    assert lines_missing(FIRST_FIX, comment) == []
    assert HOW_FIXED in comment
    assert f"Accepted: {ACCEPTED}" in comment
    # FR-744-5: it's a new comment, so the one from when the PR opened stays.
    assert github.comments[opened.id][0] == first_comment


def test_comment_gives_the_last_verdict_when_the_answer_isnt_accepted(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)

    continue_run(recording(github, rejected_twice(), remote, tmp_path))

    comment = new_comment(github)
    # FR-744-5.
    assert lines_missing(FIRST_FIX, comment) == []
    assert HOW_FIXED in comment
    assert f"Not accepted: {STILL_SIX_AGAIN}" in comment
    assert STILL_SIX not in comment


def test_comment_gives_the_reason_of_a_declined_fix_request(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    reason = "The rules say a deal is 6 tiles when there are 5 players."
    answer = implementer_turn({}, "Decline", declined=[(FIRST_ID, reason)])

    continue_run(recording(github, accepted_answer(answer), remote, tmp_path))

    # FR-744-5: how the implementer answered it.
    assert reason in new_comment(github)


def test_comment_gives_each_fix_request_the_newest_one_takes_in(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(stop_in_the_answer, tmp_path)
    ask_for_a_fix(tmp_path, SECOND_FIX)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}), SECOND_ID)

    continue_run(recording(github, roles, remote, tmp_path))

    comment = new_comment(github)
    # FR-744-5, FR-744-22.
    assert lines_missing(FIRST_FIX, comment) == []
    assert lines_missing(SECOND_FIX, comment) == []
    assert comment.index("The deal hands out") < comment.index("The rules page")


def listing_starts(
    services: Services, roles: ScriptedQuery, tmp_path: Path
) -> Services:
    """The services, with a runner that keeps the run folder's list of starts, and
    knows the ones from before a resume, as the command's does."""
    agent_list = tmp_path / "agents.jsonl"
    runner = RoleRunner(
        roles, agent_list=agent_list, transcripts=tmp_path / "transcripts"
    )
    runner.starts.extend(recorded_entries(agent_list))
    return replace(services, runner=runner)


def test_comment_lists_put_back_files_and_long_starts_of_the_whole_continuation_only(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_settings(author, "[turn_budgets]\nimplementer = 4\n")
    push_acceptance_branch(
        author, dict.fromkeys((FIRST_TEST, SECOND_TEST), "test -e TILES.md\n")
    )
    github = fake_github()
    whole_run = ScriptedQuery(
        [
            with_replies(
                implementer_turn(
                    {"TILES.md": "Tiles\n", FIRST_TEST: "true\n"}, "Add the tiles"
                ),
                6,
                "start",
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    services = run_services(github, whole_run, remote, tmp_path)
    start_run(listing_starts(services, whole_run, tmp_path))
    ask_for_a_fix(tmp_path, FIRST_FIX)
    # Stops in the fix validator's job, after the implementer's has its finish.
    stopped = ScriptedQuery(
        [
            with_replies(
                answer_turn({"TILES.md": "7 tiles\n", SECOND_TEST: "true\n"}),
                5,
                "answer",
            ),
            fails(FIX_VALIDATOR),
        ]
    )
    services = run_services(github, stopped, remote, tmp_path)
    resume(listing_starts(services, stopped, tmp_path))
    roles = ScriptedQuery([fix_validator_turn({FIRST_ID: None})])

    services = recording(github, roles, remote, tmp_path)
    continue_run(listing_starts(services, roles, tmp_path))

    comment = new_comment(github)
    # FR-744-14, FR-597-3.
    assert SECOND_TEST in comment
    assert FIRST_TEST not in comment
    # FR-744-14, FR-528-3.
    assert f"The implementer, resumed: 5 turns, {PAST_BUDGET} of 4." in comment
    assert comment.count(PAST_BUDGET) == 1
