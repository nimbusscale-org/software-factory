"""Tests of the commits on a run's branch that the run didn't make: the merge of them
into a working copy a continuation kept, and what the implementer is told of them."""

from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    RUN_BRANCH,
    SeenReviewCopies,
    push_files,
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
    working_copy,
)
from software_factory.loop.test_continued_run_acceptance_tests import commit_to
from software_factory.loop.test_continued_run_ends import (
    GIVEN_MESSAGE,
    add_to_transcript,
    stop_before_the_result,
)
from software_factory.loop.test_continued_run_fix_check_changes import (
    changed_files,
    fails,
    kept_by,
    seen_copies,
)
from software_factory.loop.test_continued_run_stopped import (
    HALF_DONE,
    SECOND_FIX,
    SECOND_ID,
    copies_made,
    stop_in_the_answer,
)
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.roles.copy_notice import made_again
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.loop.shared_setups import Setup, SharedSetups


SUBJECT = "Say who keeps the score"


def short(commit: str) -> str:
    """The start of the commit's ID, which its full ID and its short one both have."""
    return commit[:7]


def stop_after_the_answer(shared_setups: SharedSetups, folder: Path) -> FakeGitHub:
    """Continues a finished run whose answer is committed in the working copy, and then
    the fix validator's session ends with an error."""
    github, _, remote = shared_setups.copy_of(finished_run, folder)
    ask_for_a_fix(folder, FIRST_FIX)
    roles = ScriptedQuery(
        [answer_turn({"TILES.md": "7 tiles\n"}), fails(FIX_VALIDATOR)]
    )
    resume(run_services(github, roles, remote, folder))
    assert roles.turns == []
    return github


# Each way a continuation can stop, with a file that a commit on the run branch can
# change so that the merge fails: one that conflicts with the answer's commit, and one
# that git refuses because of a change that isn't committed.
STOPS_WITH_A_FAILED_MERGE = pytest.mark.parametrize(
    "stopped",
    [(stop_after_the_answer, "TILES.md"), (stop_in_the_answer, HALF_DONE)],
    ids=["committed", "not committed"],
)


def test_kept_copy_takes_in_a_commit_someone_pushed_to_the_run_branch(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, author, remote = shared_setups.copy_of(stop_in_the_answer, tmp_path)
    pushed = commit_to(author, RUN_BRANCH, {"OWNER.md": "The owner\n"}, SUBJECT)
    seen = SeenReviewCopies(tmp_path / "at-the-answer")
    seen.folder.mkdir()
    answer = answer_turn(
        {"TILES.md": "7 tiles\n"}, lambda cwd: seen.keep(cwd, "working-copy")
    )
    roles = accepted_answer(answer)

    resume(run_services(github, roles, remote, tmp_path))

    [copy] = seen.copies
    # TR-744-3: the commit itself is in the copy's history, so the push of the run
    # branch isn't refused.
    assert pushed in run_git("rev-list", "HEAD", cwd=copy).split()
    assert (copy / "OWNER.md").read_text() == "The owner\n"
    assert (copy / HALF_DONE).read_text() == "Half done\n"
    assert copies_made(tmp_path) == 1
    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-744-2.
    assert short(pushed) in prompt
    assert SUBJECT in prompt


def test_resumed_answer_that_got_its_message_is_told_of_a_commit_pushed_since(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, author, remote = shared_setups.copy_of(stop_before_the_result, tmp_path)
    given = (tmp_path / GIVEN_MESSAGE).read_text()
    add_to_transcript(tmp_path, given)
    pushed = commit_to(author, RUN_BRANCH, {"OWNER.md": "The owner\n"}, SUBJECT)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-744-2.
    assert short(pushed) in prompt


def test_implementer_is_told_of_each_commit_on_the_run_branchs_own_line(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, author, remote = shared_setups.copy_of(finished_run, tmp_path)
    runs_own = run_git("rev-parse", RUN_BRANCH, cwd=remote)
    changes = {"TILES.md": "Blue tiles\n", "OWNER.md": "The owner\n"}
    pushed = commit_to(author, RUN_BRANCH, changes, SUBJECT)
    push_files(author, {"BOARD.md": "The board\n"})
    on_default = run_git("rev-parse", "main", cwd=author)
    run_git("switch", "--quiet", RUN_BRANCH, cwd=author)
    run_git("commit", "--quiet", "--allow-empty", "-m", "Start checks", cwd=author)
    empty = run_git("rev-parse", "HEAD", cwd=author)
    run_git("merge", "--quiet", "--no-ff", "-m", "Take in main", "main", cwd=author)
    merge = run_git("rev-parse", "HEAD", cwd=author)
    run_git("push", "--quiet", "origin", RUN_BRANCH, cwd=author)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = accepted_answer(answer_turn({"RULES.md": "7 tiles\n"}))

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    commits = [pushed, merge, empty, on_default, runs_own]
    # TR-744-2: a merge is one commit, however many it brought in. An empty commit
    # changed no file.
    assert [c for c in commits if short(c) in prompt] == [pushed, merge]
    assert SUBJECT in prompt
    assert "Take in main" in prompt
    # TR-744-2: of the files they changed, the message lists the ones the run's work had
    # changed too.
    files = ["TILES.md", "OWNER.md", "BOARD.md"]
    assert [file for file in files if file in prompt] == ["TILES.md"]


@STOPS_WITH_A_FAILED_MERGE
def test_failed_merge_ends_a_resume_with_no_new_fix_request_and_leaves_the_copy(
    shared_setups: SharedSetups, tmp_path: Path, stopped: tuple[Setup, str]
) -> None:
    stop, file = stopped
    github, author, remote = shared_setups.copy_of(stop, tmp_path)
    copy = working_copy(tmp_path)

    def state() -> tuple[str, str, str]:
        return (
            run_git("rev-parse", "HEAD", cwd=copy),
            run_git("status", "--porcelain", cwd=copy),
            (copy / file).read_text(),
        )

    before = state()
    commit_to(author, RUN_BRANCH, {file: "The owner's text\n"})
    # With turns to play, so only the merge can end the continuation.
    roles = ScriptedQuery(
        [
            answer_turn({"TILES.md": "7 tiles\n"}),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # TR-744-3.
    assert roles.calls == []
    assert state() == before


@STOPS_WITH_A_FAILED_MERGE
def test_failed_merge_has_a_new_fix_request_make_the_copy_again(
    shared_setups: SharedSetups, tmp_path: Path, stopped: tuple[Setup, str]
) -> None:
    stop, file = stopped
    github, author, remote = shared_setups.copy_of(stop, tmp_path)
    pushed = commit_to(author, RUN_BRANCH, {file: "The owner's text\n"}, SUBJECT)
    ask_for_a_fix(tmp_path, SECOND_FIX)
    texts: list[str] = []
    half_done: list[bool] = []

    def looks(cwd: Path) -> None:
        texts.append((cwd / file).read_text())
        half_done.append((cwd / HALF_DONE).exists())

    roles = accepted_answer(answer_turn({"SCORES.md": "7 tiles\n"}, looks), SECOND_ID)

    resume(run_services(github, roles, remote, tmp_path))

    # TD-744-2.
    assert texts == ["The owner's text\n"]
    assert half_done == [file == HALF_DONE]
    assert copies_made(tmp_path) == 2
    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-381-4.
    assert made_again(SECOND_ID) in prompt
    # TR-744-2.
    assert short(pushed) in prompt


def test_fix_validators_changes_leave_out_a_commit_merged_after_the_answer(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, author, remote = shared_setups.copy_of(stop_after_the_answer, tmp_path)
    commit_to(author, RUN_BRANCH, {"OWNER.md": "The owner\n"})
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery([kept_by(seen, fix_validator_turn({FIRST_ID: None}))])

    resume(run_services(github, roles, remote, tmp_path))

    # FR-381-2: the merge has no finished job run again.
    assert [call.role for call in roles.calls] == [FIX_VALIDATOR]
    [copy] = seen.copies
    # TR-744-4: the commit is on the PR already.
    assert changed_files(copy) == ["TILES.md"]
    # TR-744-3, TD-439-3.
    assert (copy / "OWNER.md").exists()
    assert run_git("show", "HEAD:OWNER.md", cwd=copy) == "The owner"
