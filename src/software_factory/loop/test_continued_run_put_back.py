"""Tests of the version each acceptance test file goes back to in a continuation, and
of which files still count as put back."""

from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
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
    answer_turn,
    handed_back,
    resume,
    run_services,
)
from software_factory.loop.test_continued_run_acceptance_tests import (
    ADDED,
    CHANGED,
    MAKEFILE,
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
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path


# What someone pushed to the PR's branch as a fix to a test.
PR_FIX = '# Reads the tils.\nopen("TILES.md").readlines()\n'


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE})
    return author


def test_taken_in_file_goes_back_to_the_acceptance_branchs_version(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {CHANGED: WANTS_TILES})
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    commit_to(author, ACCEPTANCE_BRANCH, {CHANGED: WRITERS_FIX, ADDED: WANTS_TILES})
    seen = seen_copies(tmp_path)
    answer = {"TILES.md": "7 tiles\n", CHANGED: WEAKER, ADDED: WEAKER}
    roles = ScriptedQuery(
        [answer_turn(answer), kept_by(seen, fix_validator_turn({FIRST_ID: None}))]
    )

    resume(run_services(github, roles, remote, tmp_path))

    [copy] = seen.copies
    # FR-597-1.
    assert (copy / CHANGED).read_text() == WRITERS_FIX
    assert (copy / ADDED).read_text() == WANTS_TILES
    # TR-744-4: the files as they were taken in aren't among the changes.
    assert changed_files(copy) == ["TILES.md"]
    # TD-439-3.
    assert run_git("show", f"HEAD:{CHANGED}", cwd=copy) + "\n" == WRITERS_FIX


@pytest.mark.parametrize(
    "answer",
    [{}, {CHANGED: WEAKER}],
    ids=["left alone", "changed by the implementer"],
)
def test_fix_someone_pushed_to_the_prs_branch_is_the_version_a_file_goes_back_to(
    author: Path, remote: Path, tmp_path: Path, answer: dict[str, str | None]
) -> None:
    push_acceptance_branch(author, {CHANGED: WANTS_TILES})
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    commit_to(author, RUN_BRANCH, {CHANGED: PR_FIX})
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery(
        [
            answer_turn({"TILES.md": "7 tiles\n", **answer}),
            kept_by(seen, fix_validator_turn({FIRST_ID: None})),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    [copy] = seen.copies
    # FR-597-1: the run doesn't undo a commit it didn't make.
    assert (copy / CHANGED).read_text() == PR_FIX
    [answered] = handed_back(tmp_path, "implementer", FIRST_ID)
    # FR-597-1: only the implementer's own change counts as one the run put back.
    assert answered["put_back"] == list(answer)


def test_acceptance_branchs_version_wins_over_one_pushed_to_the_prs_branch(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {CHANGED: WANTS_TILES})
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    commit_to(author, RUN_BRANCH, {CHANGED: PR_FIX})
    commit_to(author, ACCEPTANCE_BRANCH, {CHANGED: WRITERS_FIX})
    texts: dict[str, str | None] = {}
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery(
        [
            answer_turn(
                {"TILES.md": "7 tiles\n", CHANGED: WEAKER}, texts_into(texts, CHANGED)
            ),
            kept_by(seen, fix_validator_turn({FIRST_ID: None})),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-2.
    assert texts == {CHANGED: WRITERS_FIX}
    [copy] = seen.copies
    # FR-597-1.
    assert (copy / CHANGED).read_text() == WRITERS_FIX


def test_file_someone_has_since_settled_no_longer_counts_as_put_back(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    on_the_pr, unsettled = "tests/on_the_pr.py", "tests/unsettled.py"
    push_acceptance_branch(
        author, dict.fromkeys((CHANGED, on_the_pr, unsettled), WANTS_TILES)
    )
    github = fake_github()
    finish_with(
        github,
        remote,
        tmp_path,
        dict.fromkeys((CHANGED, on_the_pr, unsettled), WEAKER),
    )
    commit_to(author, ACCEPTANCE_BRANCH, {CHANGED: WRITERS_FIX})
    commit_to(author, RUN_BRANCH, {on_the_pr: PR_FIX})
    roles = ScriptedQuery([fails(IMPLEMENTER.name)])

    resume(run_services(github, roles, remote, tmp_path))

    assert len(roles.calls) == 1
    # FR-744-19: the comment on a continuation that ends early lists each file that
    # still counts as put back.
    put_back = [CHANGED, on_the_pr, unsettled]
    comment = issue_comments(github)[-1]
    assert [file for file in put_back if file in comment] == [unsettled]
