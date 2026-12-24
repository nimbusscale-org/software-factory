"""Tests of a run's acceptance test files when a continuation stopped partway, and of
the ones that someone deleted."""

import json
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.loop.conftest import (
    ACCEPTANCE_BRANCH,
    RUN_BRANCH,
    fake_github,
    issue_comments,
    push_acceptance_branch,
    push_files,
)
from software_factory.loop.test_continued_run import (
    FIRST_ID,
    JOB_LIST,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    handed_back,
    job_lines,
    resume,
    run_services,
    working_copy,
)
from software_factory.loop.test_continued_run_acceptance_tests import (
    CHANGED,
    DELETED,
    MAKEFILE,
    UNCHANGED,
    WANTS_TILES,
    WEAKER,
    WRITERS_FIX,
    commit_to,
    finish_with,
    texts_into,
)
from software_factory.loop.test_continued_run_fix_check_changes import (
    changed_files,
    fails,
    kept_by,
    seen_copies,
)
from software_factory.loop.test_continued_run_put_back import PR_FIX
from software_factory.loop.test_continued_run_stopped import (
    HALF_DONE,
    SECOND_FIX,
    SECOND_ID,
)
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.test_implementer import refused

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.roles.fake_agent_sdk import RawMessage

# A test with room between its lines, so git merges a change at each end of it.
LONG_TEST = 'open("TILES.md")\n' + "# A line.\n" * 8 + "print()\n"
TOP_FIXED = LONG_TEST.replace('open("TILES.md")', 'open("TILES.md").read()')
BOTH_FIXED = TOP_FIXED.replace("print()", "print(1)")


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE})
    return author


def test_file_fixed_on_both_branches_goes_back_to_the_merge_of_the_two(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {CHANGED: LONG_TEST})
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    commit_to(author, ACCEPTANCE_BRANCH, {CHANGED: TOP_FIXED})
    stopped = ScriptedQuery(
        [answer_turn({"TILES.md": "7 tiles\n"}), fails(FIX_VALIDATOR)]
    )
    resume(run_services(github, stopped, remote, tmp_path))
    assert stopped.turns == []
    commit_to(author, RUN_BRANCH, {CHANGED: LONG_TEST.replace("print()", "print(1)")})
    ask_for_a_fix(tmp_path, SECOND_FIX)
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery(
        [
            answer_turn({"RULES.md": "7 tiles\n"}),
            kept_by(seen, fix_validator_turn({SECOND_ID: None})),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    [copy] = seen.copies
    # FR-597-1: the version the run last took in holds both fixes.
    assert (copy / CHANGED).read_text() == BOTH_FIXED
    [answered] = handed_back(tmp_path, "implementer", SECOND_ID)
    assert answered["put_back"] == []
    # TR-744-4.
    assert changed_files(copy) == ["RULES.md", "TILES.md"]


def test_file_fixed_on_the_pr_after_the_answer_no_longer_counts_as_put_back(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, dict.fromkeys((CHANGED, UNCHANGED), WANTS_TILES))
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    answer = {"TILES.md": "7 tiles\n", CHANGED: WEAKER, UNCHANGED: WEAKER}
    stopped = ScriptedQuery([answer_turn(answer), fails(FIX_VALIDATOR)])
    resume(run_services(github, stopped, remote, tmp_path))
    commit_to(author, RUN_BRANCH, {CHANGED: PR_FIX})
    roles = ScriptedQuery([fix_validator_turn({FIRST_ID: None})])

    resume(run_services(github, roles, remote, tmp_path))

    assert [call.role for call in roles.calls] == [FIX_VALIDATOR]
    before, after = issue_comments(github)[-2:]
    # FR-744-19.
    assert [file in before for file in (CHANGED, UNCHANGED)] == [True, True]
    assert [file in after for file in (CHANGED, UNCHANGED)] == [False, True]


def test_continuation_whose_merge_fails_names_the_files_put_back_before_it(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {CHANGED: WANTS_TILES})
    github = fake_github()
    finish_with(github, remote, tmp_path, {CHANGED: WEAKER})
    stopped = ScriptedQuery(
        [answer_turn({"TILES.md": "7 tiles\n"}), fails(FIX_VALIDATOR)]
    )
    resume(run_services(github, stopped, remote, tmp_path))
    commit_to(author, RUN_BRANCH, {"TILES.md": "8 tiles\n"})
    roles = ScriptedQuery([])

    resume(run_services(github, roles, remote, tmp_path))

    comment = issue_comments(github)[-1]
    # FR-744-10, FR-14: the reason names the file that conflicts.
    assert "`TILES.md`" in comment
    # FR-744-10, FR-597-4.
    assert f"`{CHANGED}`" in comment


def test_file_the_acceptance_branch_deleted_isnt_among_the_answers_changes(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, dict.fromkeys((DELETED, UNCHANGED), WANTS_TILES))
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    commit_to(author, ACCEPTANCE_BRANCH, {DELETED: None})
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery(
        [
            answer_turn({"TILES.md": "7 tiles\n"}),
            kept_by(seen, fix_validator_turn({FIRST_ID: None})),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    [copy] = seen.copies
    # TR-744-4, TD-439-3.
    assert changed_files(copy) == ["TILES.md"]
    assert not (copy / DELETED).exists()
    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-756-1.
    assert DELETED in prompt
    assert UNCHANGED not in prompt


def test_file_someone_deleted_on_the_pr_is_no_longer_an_acceptance_test_file(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, dict.fromkeys((DELETED, UNCHANGED), WANTS_TILES))
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    commit_to(author, RUN_BRANCH, {DELETED: None})
    texts: dict[str, str | None] = {}
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery(
        [
            answer_turn(
                {"TILES.md": "7 tiles\n"}, texts_into(texts, DELETED, UNCHANGED)
            ),
            kept_by(seen, fix_validator_turn({FIRST_ID: None})),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-2: the acceptance branch hasn't changed the file since the run took it.
    assert texts == {DELETED: None, UNCHANGED: WANTS_TILES}
    [copy] = seen.copies
    # FR-597-1.
    assert not (copy / DELETED).exists()
    [options] = roles.options_of(IMPLEMENTER.name)
    assert not refused(options, "Write", DELETED)
    # FR-162: the check step runs no file that's gone.
    [check] = handed_back(tmp_path, "check_step", FIRST_ID)
    assert check["failures"] == []


def test_file_the_acceptance_branch_replaced_with_a_folder_is_gone(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    in_folder = f"{DELETED}/inner.py"
    push_acceptance_branch(author, dict.fromkeys((DELETED, UNCHANGED), WANTS_TILES))
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    commit_to(author, ACCEPTANCE_BRANCH, {DELETED: None})
    commit_to(author, ACCEPTANCE_BRANCH, {in_folder: WANTS_TILES})
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-2.
    assert (working_copy(tmp_path) / in_folder).read_text() == WANTS_TILES
    # FR-162: the check step runs each file the run has, and not the one that's gone.
    [check] = handed_back(tmp_path, "check_step", FIRST_ID)
    assert check["failures"] == []


def test_files_are_taken_in_while_the_copy_holds_an_unfinished_merge(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {CHANGED: WANTS_TILES})
    github = fake_github()
    finish_with(github, remote, tmp_path, {})

    stopped = ScriptedQuery([fails(IMPLEMENTER.name)])
    resume(run_services(github, stopped, remote, tmp_path))
    copy = working_copy(tmp_path)
    run_git("switch", "--quiet", "--create", "side", cwd=copy)
    commit_file(copy, "SIDE.md", "Side\n")
    run_git("switch", "--quiet", RUN_BRANCH, cwd=copy)
    run_git("merge", "--quiet", "--no-ff", "--no-commit", "side", cwd=copy)
    commit_to(author, ACCEPTANCE_BRANCH, {CHANGED: WRITERS_FIX})
    ask_for_a_fix(tmp_path, SECOND_FIX)
    seen: list[tuple[str, bool]] = []

    def looks(cwd: Path) -> None:
        merging = (cwd / ".git" / "MERGE_HEAD").exists()
        seen.append(((cwd / CHANGED).read_text(), merging))

    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}, looks), SECOND_ID)

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-2, and the merge the implementer began is still there.
    assert seen == [(WRITERS_FIX, True)]
    [taken_in] = handed_back(tmp_path, "acceptance_commit", SECOND_ID)
    commit = str(taken_in["commit"])
    files = run_git("show", "--name-only", "--format=", commit, cwd=copy)
    # Bug: git refused to commit the files during a merge.
    assert files.split() == [CHANGED]


def test_run_keeps_its_files_when_the_acceptance_branch_is_gone(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {CHANGED: WANTS_TILES})
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    run_git("push", "--quiet", "origin", "--delete", ACCEPTANCE_BRANCH, cwd=author)
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery(
        [
            answer_turn({"TILES.md": "7 tiles\n", CHANGED: WEAKER}),
            kept_by(seen, fix_validator_turn({FIRST_ID: None})),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    [copy] = seen.copies
    # FR-597-1.
    assert (copy / CHANGED).read_text() == WANTS_TILES
    [answered] = handed_back(tmp_path, "implementer", FIRST_ID)
    assert answered["put_back"] == [CHANGED]


def test_taking_in_a_file_leaves_an_unfinished_change_uncommitted(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {CHANGED: WANTS_TILES})
    github = fake_github()
    finish_with(github, remote, tmp_path, {})

    def stops(cwd: Path) -> list[RawMessage]:
        (cwd / HALF_DONE).write_text("Half done\n")
        return [result_message(is_error=True, result="API Error: 500")]

    stopped = ScriptedQuery([RoleTurn(IMPLEMENTER.name, stops)])
    resume(run_services(github, stopped, remote, tmp_path))
    commit_to(author, ACCEPTANCE_BRANCH, {CHANGED: WRITERS_FIX})
    ask_for_a_fix(tmp_path, SECOND_FIX)
    changed: list[str] = []
    roles = accepted_answer(
        answer_turn(
            {"TILES.md": "7 tiles\n"},
            lambda cwd: changed.append((cwd / CHANGED).read_text()),
        ),
        SECOND_ID,
    )

    resume(run_services(github, roles, remote, tmp_path))

    assert changed == [WRITERS_FIX]
    [taken_in] = handed_back(tmp_path, "acceptance_commit", SECOND_ID)
    commit = str(taken_in["commit"])
    copy = working_copy(tmp_path)
    files = run_git("show", "--name-only", "--format=", commit, cwd=copy)
    # Bug: an unfinished change of the implementer's was committed with the files taken
    # in, so it didn't count as a change its next job made.
    assert files.split() == [CHANGED]


def test_fix_that_a_done_fix_request_took_in_last_is_the_version_a_file_goes_back_to(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {CHANGED: WANTS_TILES})
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    resume(run_services(github, accepted_answer(answer_turn({})), remote, tmp_path))
    fixed = commit_to(author, RUN_BRANCH, {CHANGED: PR_FIX})
    [opening] = [
        line for line in job_lines(tmp_path) if line.get("kind") == "pull_request"
    ]
    pushed = opening["handed_back"]
    assert isinstance(pushed, dict)
    taken = pushed["taken"]
    assert isinstance(taken, dict)
    # Stands in for a continuation that merged the fix after its answer and then put its
    # change on the PR.
    pushed["commit"] = taken["run_branch"] = fixed
    taken["versions"] = {CHANGED: fixed}
    with (tmp_path / JOB_LIST).open("a") as job_list:
        job_list.write(json.dumps(opening | {"fix_request": FIRST_ID}) + "\n")
    ask_for_a_fix(tmp_path, SECOND_FIX)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}), SECOND_ID)

    resume(run_services(github, roles, remote, tmp_path))

    [answered] = handed_back(tmp_path, "implementer", SECOND_ID)
    # FR-597-1.
    assert answered["put_back"] == []
    assert (working_copy(tmp_path) / CHANGED).read_text() == PR_FIX
