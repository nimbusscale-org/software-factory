"""Tests of a role run of the implementer."""

import asyncio
from typing import TYPE_CHECKING

import pytest
import yaml

from software_factory.config import factory_config
from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.eval_run import EvalServices, run_role_run
from software_factory.evals.test_case import write_case
from software_factory.evals.test_eval_run import FakeJudges
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.definition import turn_cap
from software_factory.roles.fake_agent_sdk import (
    FakeQuery,
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.implementer import IMPLEMENTER, implementer

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.evals.case import EvalCase
    from software_factory.evals.summary import RoleRunRecord
    from software_factory.roles.fake_agent_sdk import RawMessage

ISSUE_BODY = "## Why\n\nThe cart needs a total.\n"
ACCEPTANCE_TEST = "test_total.py"
# `make setup` leaves this file, so the implementer's turn can tell it ran first.
SET_UP = ".set-up"
PLACE_FILES = f"""\
set -eu
git init -q -b main
printf 'setup:\\n\\ttouch {SET_UP}\\ncheck:\\n\\t@true\\n' > Makefile
echo '{SET_UP}' > .gitignore
echo 'A shop' > README.md
echo 'def test_total(): pass' > {ACCEPTANCE_TEST}
git add -A
git commit -q -m 'Add the shop'
"""
NEW_FILE_TEXT = "def total(prices): return sum(prices)"
CHANGED_LINE = "A shop with a cart"
SUMMARY = "Adds the cart's total."
ADDS_TOTAL = "The implementer adds a total function."
EARLIER_FINDING: JsonValue = {
    "id": "R1-1",
    "status": "given",
    "file": "prices.py",
    "line": 1,
    "label": "F1",
    "mark": "important",
    "problem": "The total skips the last price.",
}


def implementer_case(
    tmp_path: Path,
    *,
    issue: bool = True,
    extra_role: dict[str, JsonValue] | None = None,
) -> Path:
    """The folder of an implementer eval case. `extra_role` holds more keys for the
    `role` section of its case.yaml."""
    role: dict[str, JsonValue] = {
        "name": "implementer",
        "runs": 1,
        "acceptance_test_files": [ACCEPTANCE_TEST],
    }
    files = {
        "case.yaml": yaml.safe_dump(
            {
                "name": "cart-total",
                "description": "D.",
                "tier": "extended",
                "tags": [],
                "default": "role",
                "role": role | (extra_role or {}),
            }
        ),
        "place-files.sh": PLACE_FILES,
        "graders/role/01-adds.md": f"---\ntype: llm\n---\n\n{ADDS_TOTAL}\n",
    }
    if issue:
        files["issue.md"] = ISSUE_BODY
    return write_case(tmp_path / "cases" / "cart-total", files)


def implementer_turn(seen: dict[str, bool]) -> RoleTurn:
    """The implementer adds a file and changes one, and hands back its result.

    It notes in `seen` whether `make setup` had run, and whether the acceptance test
    file was there, when it started.
    """

    def turn(cwd: Path) -> list[RawMessage]:
        seen["set_up"] = (cwd / SET_UP).is_file()
        seen["acceptance_test"] = (cwd / ACCEPTANCE_TEST).is_file()
        (cwd / "prices.py").write_text(f"{NEW_FILE_TEXT}\n")
        (cwd / "README.md").write_text(f"{CHANGED_LINE}\n")
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "`make check` passed.",
            "summary": SUMMARY,
            "declined": [],
            "disagreements": [],
            "decisions": [],
            "missing_reasons": [],
            "wrong_acceptance_tests": [],
            "commit_message": "Add the cart's total",
        }
        return [result_message(structured_output=result)]

    return RoleTurn(IMPLEMENTER.name, turn)


def run_case(
    case: EvalCase, roles: ScriptedQuery, judges: FakeJudges, tmp_path: Path
) -> RoleRunRecord:
    assert case.role is not None
    services = EvalServices(
        role_query=roles,
        judge_query=judges,
        session_query=FakeQuery([]),
        transcripts=tmp_path / "transcripts",
        role_users=FAKE_ROLE_USERS,
    )
    return asyncio.run(run_role_run(case, case.role, 1, services))


def test_role_run_of_the_implementer_starts_it_as_a_run_does(tmp_path: Path) -> None:
    seen: dict[str, bool] = {}
    roles = ScriptedQuery([implementer_turn(seen)])
    judges = FakeJudges({"adds": ["pass"] * 3})

    record = run_case(load_case(implementer_case(tmp_path)), roles, judges, tmp_path)

    assert record.role_error is None
    [call] = roles.calls
    role = implementer([ACCEPTANCE_TEST])
    # TR-38.
    assert call.role == IMPLEMENTER.name
    assert (call.options.model, call.options.effort) == (role.model, role.effort)
    assert call.options.max_turns == turn_cap(
        factory_config().settings.turn_budgets.implementer
    )
    assert seen["set_up"]
    # TR-53.
    assert {"WebSearch", "WebFetch"} <= set(call.options.disallowed_tools)
    # TR-47: the issue and the acceptance test files its eval case sets.
    assert ISSUE_BODY.strip() in call.prompt
    assert isinstance(call.options.system_prompt, dict)
    append = str(call.options.system_prompt.get("append"))
    assert f"- `{ACCEPTANCE_TEST}`\n" in append
    assert seen["acceptance_test"]


def test_judges_of_an_implementer_role_run_see_its_result_and_its_changes(
    tmp_path: Path,
) -> None:
    roles = ScriptedQuery([implementer_turn({})])
    judges = FakeJudges({"adds": ["pass"] * 3})

    record = run_case(load_case(implementer_case(tmp_path)), roles, judges, tmp_path)

    assert record.role_error is None
    assert len(judges.prompts) == 3
    for prompt in judges.prompts:
        # TD-42: an implementer role run's judges see its result and the diff of what
        # it changed, new files included.
        assert ADDS_TOTAL in prompt
        assert SUMMARY in prompt
        assert NEW_FILE_TEXT in prompt
        assert CHANGED_LINE in prompt


def test_implementer_case_with_no_issue_fails_to_load(tmp_path: Path) -> None:
    folder = implementer_case(tmp_path, issue=False)

    with pytest.raises(EvalCaseError) as error:
        load_case(folder)

    # TR-47: a run's first start of the implementer always has the issue.
    assert "issue.md" in str(error.value)


def test_implementer_case_with_earlier_findings_fails_to_load(tmp_path: Path) -> None:
    folder = implementer_case(
        tmp_path, extra_role={"earlier_findings": [EARLIER_FINDING]}
    )

    with pytest.raises(EvalCaseError) as error:
        load_case(folder)

    # TR-47: a run's first start of the implementer has no earlier findings.
    assert "earlier_findings" in str(error.value)
