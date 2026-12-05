"""Tests of which inputs an eval case of the planner or the plan reviewer sets."""

from typing import TYPE_CHECKING

import pytest

from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.test_planning_role_runs import (
    BLUEPRINT,
    ISSUE_NUMBER,
    PULL_REQUEST,
    planning_case,
)

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue


PLANNING_ROLE: dict[str, JsonValue] = {
    "runs": 1,
    "blueprint": BLUEPRINT,
    "issue_number": ISSUE_NUMBER,
}


@pytest.mark.parametrize(
    ("name", "key", "value"),
    [
        ("planner", "acceptance_test_files", ["tests/test_tiles.py"]),
        ("planner", "findings_to_check", []),
        ("planner", "findings_to_validate", []),
        ("plan-reviewer", "acceptance_test_files", ["tests/test_tiles.py"]),
        ("plan-reviewer", "findings_to_check", []),
        ("quality-reviewer", "pull_requests", [PULL_REQUEST]),
        ("quality-reviewer", "blueprint", BLUEPRINT),
        ("doc-reviewer", "issue_number", ISSUE_NUMBER),
        ("fact-checker", "pull_requests", [PULL_REQUEST]),
    ],
)
def test_input_the_role_isnt_given_is_refused(
    tmp_path: Path, name: str, key: str, value: JsonValue
) -> None:
    base = PLANNING_ROLE if name in ("planner", "plan-reviewer") else {"runs": 1}
    folder = planning_case(tmp_path, {**base, "name": name, key: value})

    # TR-47.
    with pytest.raises(EvalCaseError, match=f"{key} for the role {name}"):
        load_case(folder)


@pytest.mark.parametrize("name", ["planner", "plan-reviewer"])
def test_planning_case_with_no_blueprint_is_refused(tmp_path: Path, name: str) -> None:
    folder = planning_case(
        tmp_path, {"name": name, "runs": 1, "issue_number": ISSUE_NUMBER}
    )

    # TR-47: the planning loop always starts the role on the PR's blueprint.
    with pytest.raises(EvalCaseError, match="blueprint"):
        load_case(folder)


@pytest.mark.parametrize("name", ["planner", "plan-reviewer"])
def test_planning_case_with_an_issue_and_no_issue_number_is_refused(
    tmp_path: Path, name: str
) -> None:
    folder = planning_case(tmp_path, {"name": name, "runs": 1, "blueprint": BLUEPRINT})

    # TR-47: the planning loop gives the role the issue's number with its body.
    with pytest.raises(EvalCaseError, match="issue_number"):
        load_case(folder)
