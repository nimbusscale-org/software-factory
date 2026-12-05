"""Tests of the fact checker's inputs an eval case's `case.yaml` sets."""

from typing import TYPE_CHECKING

import pytest
import yaml

from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.test_case import PLACE_FILES, ROLE_GRADER, write_case
from software_factory.loop.conftest import doc_to_check, finding

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.evals.case import RoleRuns

ISSUE: dict[str, JsonValue] = {
    "number": 12,
    "state": "CLOSED",
    "title": "Add the tiles",
    "body": "The tiles.",
    "comments": [],
    "parent": None,
    "sub_issues": [],
}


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


def labeled(fields: JsonValue, label: str) -> JsonValue:
    assert isinstance(fields, dict)
    return fields | {"label": label}


def to_check(finding_id: str, reviewer: str, fields: JsonValue) -> JsonValue:
    assert isinstance(fields, dict)
    return {"id": finding_id, "reviewer": reviewer, **fields}


def quality_to_check(problem: str) -> JsonValue:
    fields = labeled(finding("to_check", problem), "V1")
    assert isinstance(fields, dict)
    return fields


def test_fact_checker_gets_its_findings_to_check_in_id_order(tmp_path: Path) -> None:
    role = load_role_case(
        tmp_path / "fact-check",
        {
            "name": "fact-checker",
            "findings_to_check": [
                to_check("R2-10", "doc-reviewer", doc_to_check("Is #12 closed?")),
                to_check("R2-2", "quality-reviewer", quality_to_check("Is it 200?")),
            ],
            "issues": [ISSUE],
        },
    )

    # TR-47: in the order a round numbers them, with the reviewer that reported each.
    assert [n.finding_id for n in role.findings_to_check] == ["R2-2", "R2-10"]
    assert [n.finding.reviewer for n in role.findings_to_check] == [
        "quality reviewer",
        "doc reviewer",
    ]
    assert "What to check: The comments on the issue." in (
        role.findings_to_check[1].finding.problem
    )
    # TD-61.
    assert [i.number for i in role.issues] == [12]
    assert role.reviewer is None


@pytest.mark.parametrize(
    ("role", "error"),
    [
        (
            {"name": "fact-checker", "issues": [ISSUE]},
            r"has no findings_to_check for the fact checker",
        ),
        (
            {
                "name": "quality-reviewer",
                "findings_to_check": [
                    to_check("R1-1", "doc-reviewer", doc_to_check("Is #12 closed?"))
                ],
            },
            r"has findings_to_check for the role quality-reviewer",
        ),
        (
            {"name": "doc-reviewer", "issues": [ISSUE]},
            r"has issues for the role doc-reviewer",
        ),
        (
            {
                "name": "fact-checker",
                "findings_to_check": [
                    to_check("R1-1", "quality-reviewer", finding("important", "Off."))
                ],
            },
            r"finding to check R1-1, with the label F1 and the mark important",
        ),
        (
            {
                "name": "fact-checker",
                "findings_to_check": [
                    to_check("R1-1", "doc-reviewer", quality_to_check("Is it 200?"))
                ],
            },
            r"finding to check R1-1, which isn't a finding in the doc reviewer's",
        ),
        (
            {
                "name": "fact-checker",
                "findings_to_check": [
                    to_check("R1-1", "doc-reviewer", doc_to_check("Is #12 closed?")),
                    to_check("R1-1", "quality-reviewer", quality_to_check("200?")),
                ],
            },
            r"more than one finding to check with the ID R1-1",
        ),
        (
            {
                "name": "fact-checker",
                "findings_to_check": [
                    to_check("R1-1", "doc-reviewer", doc_to_check("Is #12 closed?")),
                    to_check("R2-1", "quality-reviewer", quality_to_check("200?")),
                ],
            },
            r"findings to check from rounds 1 and 2",
        ),
        (
            {
                "name": "fact-checker",
                "findings_to_check": [
                    to_check("R1-1", "doc-reviewer", doc_to_check("Is #12 closed?"))
                ],
                "issues": [ISSUE, ISSUE | {"title": "Tiles again"}],
            },
            r"more than one issue with the number 12",
        ),
        (
            {
                "name": "fact-checker",
                "findings_to_check": [
                    to_check("R1-1", "doc-reviewer", doc_to_check("Is #12 closed?"))
                ],
                "issues": [ISSUE | {"labels": ["tiles"]}],
            },
            r"isn't a valid case\.yaml:(.|\n)*issues\.0\.labels",
        ),
    ],
    ids=[
        "no findings to check",
        "findings to check for a reviewer",
        "issues for a reviewer",
        "not a finding to check labeled V1",
        "fields of another reviewer's finding",
        "repeated ID",
        "two rounds",
        "repeated issue number",
        "issue field IssueDetails doesn't have",
    ],
)
def test_fact_checker_case_whose_inputs_a_run_couldnt_give_fails_to_load(
    tmp_path: Path, role: dict[str, JsonValue], error: str
) -> None:
    # TR-47: an eval case can't set an input a run couldn't give the role.
    with pytest.raises(EvalCaseError, match=error):
        load_role_case(tmp_path / "fact-check", role)
