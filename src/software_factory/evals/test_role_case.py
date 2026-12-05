from typing import TYPE_CHECKING

import pytest
import yaml

from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.test_case import PLACE_FILES, ROLE_GRADER, write_case
from software_factory.loop.conftest import finding

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.evals.case import RoleRuns


def role_case_yaml(role: dict[str, JsonValue]) -> str:
    return yaml.safe_dump(
        {
            "name": "role-case",
            "description": "D.",
            "tier": "extended",
            "tags": [],
            "default": "role",
            "role": role,
        }
    )


def labeled(fields: JsonValue, label: str) -> JsonValue:
    assert isinstance(fields, dict)
    return fields | {"label": label}


def load_role_case(folder: Path, role: dict[str, JsonValue]) -> RoleRuns:
    write_case(
        folder,
        {
            "case.yaml": role_case_yaml(role),
            "place-files.sh": PLACE_FILES,
            "graders/role/01.md": ROLE_GRADER,
        },
    )
    case = load_case(folder)
    assert case.role is not None
    return case.role


def test_role_runs_acceptance_test_files_load(tmp_path: Path) -> None:
    role = load_role_case(
        tmp_path / "role-case",
        {
            "name": "quality-reviewer",
            "acceptance_test_files": ["tests/test_total.py"],
        },
    )

    # TR-47.
    assert role.acceptance_test_files == ("tests/test_total.py",)


def test_role_case_that_sets_no_inputs_gives_the_role_none(tmp_path: Path) -> None:
    role = load_role_case(tmp_path / "role-case", {"name": "quality-reviewer"})

    # TR-47.
    assert role.acceptance_test_files == ()


@pytest.mark.parametrize("name", ["quality-reviewer", "doc-reviewer"])
def test_reviewer_case_with_earlier_findings_fails_to_load(
    tmp_path: Path, name: str
) -> None:
    fields = finding("nit", "The name is vague.")
    assert isinstance(fields, dict)
    earlier: JsonValue = {"id": "R1-1", **fields}

    # TR-47, TR-21: a run gives a reviewer no findings from an earlier review.
    with pytest.raises(EvalCaseError, match=r"(.|\n)*earlier_findings"):
        load_role_case(
            tmp_path / "role-case", {"name": name, "earlier_findings": [earlier]}
        )
