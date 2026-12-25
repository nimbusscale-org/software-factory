"""Tests of the checks of a continuation's work on a run branch that took in newer
commits of the default branch, which aren't the run's work."""

from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.conftest import make_author, run_git
from software_factory.loop.conftest import (
    ACCEPTANCE_BRANCH,
    RUN_BRANCH,
    fake_github,
    meet_the_contract,
    push_acceptance_branch,
    push_files,
    push_settings,
)
from software_factory.loop.test_continued_run import (
    FIRST_FIX,
    FIRST_ID,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    finish_a_run,
    handed_back,
    resume,
    run_services,
)
from software_factory.loop.test_continued_run_acceptance_tests import (
    ADDED,
    CHANGED,
    COMMENT_FIXED,
    MAKEFILE,
    UNCHANGED,
    WANTS_TILES,
    WRITERS_FIX,
    commit_to,
    finish_with,
)
from software_factory.loop.test_run_check_step_new_ids import (
    FR_ISSUE,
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

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.loop.shared_setups import SharedSetups

OTHERS_ITEM = requirement("FR-1", "have tiles")


def finished_run_with_protected_files(_: SharedSetups, folder: Path) -> FakeGitHub:
    author = make_author(folder)
    meet_the_contract(author)
    push_files(author, PROJECT)
    github = fake_github()
    finish_a_run(github, author, folder / "remote.git", folder)
    return github


def finish_and_take_in_main(shared_setups: SharedSetups, folder: Path) -> FakeGitHub:
    """Finishes a run, and merges the default branch into its run branch, with someone
    else's change to a protected file and someone else's spec item. The default branch
    then moves on by one more commit. Then asks for a fix."""
    github, author, _ = shared_setups.copy_of(finished_run_with_protected_files, folder)
    push_files(
        author,
        {
            "ruff.toml": "line-length = 100\n",
            FUNCTIONAL_SPEC: functional_spec(OTHERS_ITEM),
        },
    )
    run_git("fetch", "--quiet", "origin", RUN_BRANCH, cwd=author)
    run_git("switch", "--quiet", "--create", RUN_BRANCH, "FETCH_HEAD", cwd=author)
    run_git("merge", "--quiet", "--no-ff", "-m", "Take in main", "main", cwd=author)
    run_git("push", "--quiet", "origin", RUN_BRANCH, cwd=author)
    run_git("switch", "--quiet", "main", cwd=author)
    push_files(author, {"ruff.toml": "line-length = 110\n"})
    ask_for_a_fix(folder, FIRST_FIX)
    return github


def test_protected_file_the_default_branch_changed_needs_no_reason(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finish_and_take_in_main, tmp_path)
    roles = ScriptedQuery(
        [
            answer_turn({"lint/rules.toml": 'select = ["E"]\n'}),
            gives_reasons(answer_turn({}), {"lint/rules.toml": RULES_REASON}),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    _, retry = roles.prompts_of(IMPLEMENTER.name)
    # FR-647-2: only the run's own work needs a reason.
    assert "lint/rules.toml" in retry
    assert "ruff.toml" not in retry


def test_spec_item_the_default_branch_added_isnt_one_the_runs_work_adds(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finish_and_take_in_main, tmp_path)
    plain = functional_spec(OTHERS_ITEM, requirement("FR-2", "deal tiles"))
    numbered = functional_spec(OTHERS_ITEM, requirement(FR_ISSUE, "deal tiles"))
    roles = ScriptedQuery(
        [
            answer_turn({FUNCTIONAL_SPEC: plain}),
            answer_turn({FUNCTIONAL_SPEC: numbered}),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    _, retry = roles.prompts_of(IMPLEMENTER.name)
    # FR-468-1.
    assert names(retry, "FR-2")
    assert not names(retry, "FR-1")


def test_doc_check_compares_with_the_default_branchs_commit_on_the_run_branch(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, author, remote = shared_setups.copy_of(finish_and_take_in_main, tmp_path)
    merged = run_git("rev-parse", "main~1", cwd=author)
    # A standards plugin whose doc check only keeps the commit it compares with, which
    # is its second argument.
    base = tmp_path / "base"
    scripts = tmp_path / "plugin" / "skills" / "standards"
    scripts.mkdir(parents=True)
    (scripts / "check_docs.py").write_text(
        f"import sys\nopen({str(base)!r}, 'w').write(sys.argv[2])\n"
    )
    (scripts / "check_tests.py").write_text("")
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))
    services = run_services(github, roles, remote, tmp_path)

    resume(replace(services, standards_plugin=tmp_path / "plugin"))

    # FR-162: the doc check is of the run's work, not of the default branch's.
    assert run_git("rev-parse", base.read_text(), cwd=author) == merged


def test_acceptance_test_file_under_a_protected_path_needs_no_reason(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": MAKEFILE})
    push_settings(author, '[protected_files]\npaths = ["tests/"]\n')
    push_acceptance_branch(author, dict.fromkeys((CHANGED, UNCHANGED), WANTS_TILES))
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    commit_to(author, ACCEPTANCE_BRANCH, {CHANGED: WRITERS_FIX, ADDED: WANTS_TILES})
    answer = {"TILES.md": "7 tiles\n", UNCHANGED: COMMENT_FIXED}
    roles = accepted_answer(answer_turn(answer))

    resume(run_services(github, roles, remote, tmp_path))

    # FR-647-2.
    [check] = handed_back(tmp_path, "check_step", FIRST_ID)
    assert check["failures"] == []
    [prompt] = roles.prompts_of(FIX_VALIDATOR)
    # TR-744-4: the fix validator's list of protected files leaves them out too.
    files = (CHANGED, ADDED, UNCHANGED)
    assert [file for file in files if file in prompt] == []
