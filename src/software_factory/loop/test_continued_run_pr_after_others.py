"""Tests of what a continuation puts on the run's PR when someone else changed the run
branch or the acceptance branch too."""

from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    ACCEPTANCE_BRANCH,
    RUN_BRANCH,
    board_status,
    fake_github,
    push_acceptance_branch,
    push_files,
)
from software_factory.loop.test_continued_run import (
    FIRST_FIX,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    finished_run,
    run_services,
)
from software_factory.loop.test_continued_run_acceptance_tests import (
    CHANGED,
    MAKEFILE,
    WANTS_TILES,
    WEAKER,
    WRITERS_FIX,
    commit_to,
    finish_with,
)
from software_factory.loop.test_continued_run_newer_commits import SUBJECT, short
from software_factory.loop.test_continued_run_put_back import PR_FIX
from software_factory.loop.test_continued_run_updates_pr import continue_run
from software_factory.loop.test_run_protected_files import (
    PROJECT,
    RULES_REASON,
    gives_reasons,
)
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.loop.shared_setups import SharedSetups

# In a folder whose files `PROJECT` protects.
PROTECTED_TEST = "lint/check_tiles.py"


def test_description_lists_only_protected_files_the_runs_own_work_changed(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT | {"Makefile": MAKEFILE})
    push_acceptance_branch(author, {PROTECTED_TEST: WANTS_TILES})
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    commit_to(author, RUN_BRANCH, {"ruff.toml": "line-length = 100\n"})
    commit_to(author, ACCEPTANCE_BRANCH, {PROTECTED_TEST: WRITERS_FIX})
    answer = gives_reasons(
        answer_turn({"lint/rules.toml": 'select = ["E"]\n'}),
        {"lint/rules.toml": RULES_REASON},
    )

    continue_run(run_services(github, accepted_answer(answer), remote, tmp_path))

    [opened] = github.pull_requests
    files = ["ruff.toml", PROTECTED_TEST, "lint/rules.toml"]
    # FR-647-3.
    assert [f for f in files if f"`{f}`" in opened.body] == ["lint/rules.toml"]


def test_pr_doesnt_wait_for_a_put_back_file_that_someone_has_since_fixed(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": MAKEFILE})
    push_acceptance_branch(author, {CHANGED: WANTS_TILES})
    github = fake_github()
    finish_with(github, remote, tmp_path, {CHANGED: WEAKER})
    # FR-597-2.
    assert board_status(github) == "Needs attention"
    commit_to(author, RUN_BRANCH, {CHANGED: PR_FIX})
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    continue_run(run_services(github, roles, remote, tmp_path))

    # FR-744-19, FR-744-6.
    assert board_status(github) == "In review"


def test_comment_on_the_pr_leaves_out_the_commits_the_implementer_is_told_of(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, author, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    pushed = commit_to(author, RUN_BRANCH, {"OWNER.md": "The owner\n"}, SUBJECT)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    continue_run(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-744-2.
    assert short(pushed) in prompt
    [opened] = github.pull_requests
    comment = github.comments[opened.id][-1]
    # FR-744-5: the comment gives the fix request, and nothing else the message had.
    assert short(pushed) not in comment
    assert SUBJECT not in comment
