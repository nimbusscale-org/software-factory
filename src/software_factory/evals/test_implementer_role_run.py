from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.eval_run import role_model
from software_factory.evals.test_eval_run import FakeJudges
from software_factory.evals.test_implementer_case import (
    CHANGED_LINE,
    NEW_FILE_TEXT,
    PLACE_FILES,
    SET_UP,
    implementer_case,
    implementer_turn,
    run_case,
)
from software_factory.roles.fake_agent_sdk import RoleTurn, ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.roles.fake_agent_sdk import RawMessage


def test_summary_keeps_the_diff_the_judges_read(tmp_path: Path) -> None:
    roles = ScriptedQuery([implementer_turn({})])
    judges = FakeJudges({"adds": ["pass"] * 3})
    case = load_case(implementer_case(tmp_path))

    record = run_case(case, roles, judges, tmp_path)

    assert case.role is not None
    # TD-46.
    assert record.role_diff is not None
    assert NEW_FILE_TEXT in record.role_diff
    assert CHANGED_LINE in record.role_diff
    # TR-38: the implementer runs on its own model.
    assert role_model(case.role) == IMPLEMENTER.model


def test_setup_that_leaves_a_file_git_doesnt_ignore_aborts_the_role_run(
    tmp_path: Path,
) -> None:
    folder = implementer_case(tmp_path)
    (folder / "place-files.sh").write_text(
        PLACE_FILES.replace(f"echo '{SET_UP}' > .gitignore\n", ""), encoding="utf-8"
    )
    roles = ScriptedQuery([])
    judges = FakeJudges({})

    record = run_case(load_case(folder), roles, judges, tmp_path)

    # TR-38: the eval refuses a setup that leaves a file git doesn't ignore, so the
    # diff never shows it as the implementer's work.
    assert record.role_error is not None
    assert SET_UP in record.role_error
    assert "implementer's diff" in record.role_error
    assert roles.calls == []
    assert record.graders == []
    # TD-46: the implementer never started, so there's no diff of its work to keep.
    assert record.role_diff is None


def test_judges_see_a_change_the_implementer_committed(tmp_path: Path) -> None:
    turn = implementer_turn({})

    def commits(cwd: Path) -> list[RawMessage]:
        messages = turn.play(cwd)
        # In a thread of its own, since the turn plays inside the role runner's event
        # loop, and run_git starts one.
        with ThreadPoolExecutor(1) as thread:
            thread.submit(run_git, "add", "--all", cwd=cwd).result()
            thread.submit(run_git, "commit", "-q", "-m", "Add", cwd=cwd).result()
        return messages

    roles = ScriptedQuery([RoleTurn(IMPLEMENTER.name, commits)])
    judges = FakeJudges({"adds": ["pass"] * 3})

    record = run_case(load_case(implementer_case(tmp_path)), roles, judges, tmp_path)

    assert record.role_error is None
    # TD-42: the diff runs from the commit the implementer started from, so a change
    # it committed is in it too.
    for prompt in judges.prompts:
        assert NEW_FILE_TEXT in prompt
        assert CHANGED_LINE in prompt


def test_case_whose_script_leaves_another_branch_checked_out_is_refused(
    tmp_path: Path,
) -> None:
    folder = implementer_case(tmp_path)
    (folder / "place-files.sh").write_text(
        PLACE_FILES + "git checkout -q -b total\n", encoding="utf-8"
    )
    roles = ScriptedQuery([])
    judges = FakeJudges({})

    with pytest.raises(EvalCaseError) as error:
        run_case(load_case(folder), roles, judges, tmp_path)

    # TR-47: a run's first start of the implementer is on the work before the
    # change, which an implementer eval case's script leaves on main.
    assert "main" in str(error.value)
    assert roles.calls == []
