"""Tests of a continuation whose run branch someone else pushed to, or rewrote: what
counts as the run's own work, and what the implementer is told."""

import json
from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    RUN_BRANCH,
    fake_github,
    push_acceptance_branch,
    push_files,
)
from software_factory.loop.test_continued_run import (
    FIRST_FIX,
    FIRST_ID,
    JOB_LIST,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    finish_a_run,
    handed_back,
    job_lines,
    resume,
    run_services,
    working_copy,
)
from software_factory.loop.test_continued_run_acceptance_tests import (
    CHANGED,
    COMMENT_FIXED,
    MAKEFILE,
    UNCHANGED,
    WANTS_TILES,
    WEAKER,
    WRITERS_FIX,
    commit_to,
    finish_with,
)
from software_factory.loop.test_continued_run_fix_check_changes import (
    changed_files,
    fails,
    kept_by,
    seen_copies,
)
from software_factory.loop.test_continued_run_newer_commits import (
    SUBJECT,
    short,
    stop_after_the_answer,
)
from software_factory.loop.test_continued_run_stopped import SECOND_FIX, SECOND_ID
from software_factory.loop.test_run_check_step_new_ids import (
    FUNCTIONAL_SPEC,
    functional_spec,
    names,
    requirement,
)
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.loop.test_run_protected_files import (
    PROJECT,
    RULES_REASON,
    gives_reasons,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path


def rebase_run_branch(author: Path) -> list[str]:
    """Rebases the run branch on GitHub on the default branch, and hands back the IDs of
    its own commits, oldest first."""
    run_git("fetch", "--quiet", "origin", RUN_BRANCH, cwd=author)
    run_git("switch", "--quiet", "--force-create", RUN_BRANCH, "FETCH_HEAD", cwd=author)
    run_git("rebase", "--quiet", "main", cwd=author)
    run_git("push", "--quiet", "--force", "origin", RUN_BRANCH, cwd=author)
    commits = run_git("rev-list", "--reverse", "main..HEAD", cwd=author).split()
    run_git("switch", "--quiet", "main", cwd=author)
    return commits


def test_continuation_goes_on_after_someone_rebased_the_run_branch(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT | {"Makefile": MAKEFILE})
    push_acceptance_branch(author, dict.fromkeys((CHANGED, UNCHANGED), WANTS_TILES))
    github = fake_github()
    finish_with(github, remote, tmp_path, {UNCHANGED: COMMENT_FIXED})
    commit_to(author, RUN_BRANCH, {CHANGED: WRITERS_FIX}, SUBJECT)
    push_files(author, {"BOARD.md": "The board\n", "ruff.toml": "line-length = 100\n"})
    *runs_own, owners = rebase_run_branch(author)
    on_default = run_git("rev-parse", "main", cwd=author)
    answer = {"RULES.md": "7 tiles\n", CHANGED: WEAKER}
    roles = accepted_answer(answer_turn(answer))

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-3.
    assert [call.role for call in roles.calls] == [IMPLEMENTER.name, FIX_VALIDATOR]
    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    commits = [*runs_own, on_default, owners]
    # TR-744-2: a commit of the run's that was only rebased is still the run's.
    assert [c for c in commits if short(c) in prompt] == [owners]
    # TR-756-1.
    assert CHANGED in prompt
    assert UNCHANGED not in prompt
    [answered] = handed_back(tmp_path, "implementer", FIRST_ID)
    # FR-597-1.
    assert answered["put_back"] == [CHANGED]
    assert (working_copy(tmp_path) / CHANGED).read_text() == WRITERS_FIX
    [check] = handed_back(tmp_path, "check_step", FIRST_ID)
    # FR-647-2.
    assert check["failures"] == []


def test_kept_copy_goes_on_after_someone_rebased_the_run_branch(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_after_the_answer(github, author, remote, tmp_path)
    push_files(author, {"BOARD.md": "The board\n"})
    *_, rebased = rebase_run_branch(author)
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery([kept_by(seen, fix_validator_turn({FIRST_ID: None}))])

    resume(run_services(github, roles, remote, tmp_path))

    assert [call.role for call in roles.calls] == [FIX_VALIDATOR]
    copy = working_copy(tmp_path)
    # TR-744-3.
    assert rebased in run_git("rev-list", "HEAD", cwd=copy).split()
    [validation] = seen.copies
    # TR-744-4: what the rebase brought in is on the PR.
    assert changed_files(validation) == ["TILES.md"]


def test_commit_someone_dropped_from_the_run_branch_isnt_put_back(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    finish_a_run(github, author, remote, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    commit_to(author, RUN_BRANCH, {"DROPPED.md": "Not wanted\n"})
    stopped = ScriptedQuery(
        [answer_turn({"TILES.md": "7 tiles\n"}), fails(FIX_VALIDATOR)]
    )
    resume(run_services(github, stopped, remote, tmp_path))
    run_git(
        "push",
        "--quiet",
        "--force",
        "origin",
        f"{RUN_BRANCH}~1:{RUN_BRANCH}",
        cwd=author,
    )
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery([kept_by(seen, fix_validator_turn({FIRST_ID: None}))])

    resume(run_services(github, roles, remote, tmp_path))

    [validation] = seen.copies
    # TR-744-4: the run's work has only its own change that isn't on the PR.
    assert changed_files(validation) == ["TILES.md"]
    assert not (validation / "DROPPED.md").exists()


def test_protected_file_someone_else_changed_on_the_run_branch_needs_no_reason(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    github = fake_github()
    finish_a_run(github, author, remote, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    pushed = commit_to(author, RUN_BRANCH, {"ruff.toml": "line-length = 100\n"})
    # What a continuation that brought the PR up to date with the commit leaves in the
    # job list, before someone pushes to the PR again.
    [opening] = [
        line for line in job_lines(tmp_path) if line.get("kind") == "pull_request"
    ]
    done = opening["handed_back"]
    assert isinstance(done, dict)
    done["commit"] = pushed
    with (tmp_path / JOB_LIST).open("a") as job_list:
        job_list.write(json.dumps(opening | {"fix_request": FIRST_ID}) + "\n")
    commit_to(author, RUN_BRANCH, {"lint/other.toml": "select = []\n"})
    ask_for_a_fix(tmp_path, SECOND_FIX)
    roles = ScriptedQuery(
        [
            answer_turn({"lint/rules.toml": 'select = ["E"]\n'}),
            gives_reasons(answer_turn({}), {"lint/rules.toml": RULES_REASON}),
            fix_validator_turn({SECOND_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    _, retry = roles.prompts_of(IMPLEMENTER.name)
    files = ["ruff.toml", "lint/other.toml", "lint/rules.toml"]
    # FR-647-2: only a file the run's work changes needs a reason.
    assert [file for file in files if file in retry] == ["lint/rules.toml"]


def test_spec_item_someone_else_added_on_the_run_branch_isnt_the_runs(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    finish_a_run(github, author, remote, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    others = requirement("FR-1", "have tiles")
    commit_to(author, RUN_BRANCH, {FUNCTIONAL_SPEC: functional_spec(others)})
    both = functional_spec(others, requirement("FR-2", "deal tiles"))
    roles = ScriptedQuery(
        [
            answer_turn({FUNCTIONAL_SPEC: both}),
            answer_turn({FUNCTIONAL_SPEC: functional_spec(others)}),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    _, retry = roles.prompts_of(IMPLEMENTER.name)
    # FR-468-1.
    assert names(retry, "FR-2")
    assert not names(retry, "FR-1")


def test_answer_given_back_after_a_stop_names_a_commit_pushed_since(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_after_the_answer(github, author, remote, tmp_path)
    # A line separator, which some code reads as the end of a line.
    subject = f"Say who\u2028{SUBJECT}"
    pushed = commit_to(author, RUN_BRANCH, {"OWNER.md": "The owner\n"}, subject)
    roles = ScriptedQuery(
        [
            fix_validator_turn({FIRST_ID: "The deal still hands out 6 tiles."}),
            answer_turn({"TILES.md": "7 tiles, not 6\n"}),
            fails(FIX_VALIDATOR),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    [given_back] = roles.prompts_of(IMPLEMENTER.name)
    # TR-744-2.
    assert short(pushed) in given_back
    assert SUBJECT in given_back


def test_implementer_is_told_of_a_commit_once(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    finish_a_run(github, author, remote, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    pushed = commit_to(author, RUN_BRANCH, {"OWNER.md": "The owner\n"}, SUBJECT)
    roles = ScriptedQuery(
        [
            answer_turn({"TILES.md": "6 tiles\n"}),
            fix_validator_turn({FIRST_ID: "The deal still hands out 6 tiles."}),
            answer_turn({"TILES.md": "7 tiles\n"}),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    prompts = roles.prompts_of(IMPLEMENTER.name)
    # TR-744-2: it's told as the continuation starts, and not in each message after.
    assert [short(pushed) in prompt for prompt in prompts] == [True, False]


def test_new_fix_request_is_told_when_the_changes_for_the_earlier_one_are_gone(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_after_the_answer(github, author, remote, tmp_path)
    commit_to(author, RUN_BRANCH, {"TILES.md": "The owner's tiles\n"})
    ask_for_a_fix(tmp_path, SECOND_FIX)
    roles = accepted_answer(answer_turn({"RULES.md": "7 tiles\n"}), SECOND_ID)

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-756-2.
    assert "earlier fix requests is gone" in prompt
    # TR-756-1.
    assert "`TILES.md`" in prompt
