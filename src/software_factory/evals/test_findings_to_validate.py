"""Tests of the fix validator's inputs an eval case's `case.yaml` sets."""

from typing import TYPE_CHECKING

import pytest

from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.test_case import PLACE_FILES, ROLE_GRADER, write_case
from software_factory.evals.test_findings_to_check import (
    labeled,
    quality_to_check,
    role_case_yaml,
    to_check,
)
from software_factory.loop.conftest import doc_finding, finding

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.evals.case import RoleRuns

DECLINE_REASON = "The issue asks for no tile count."


def to_validate(
    finding_id: str,
    fields: JsonValue,
    reviewer: str = "quality-reviewer",
    declined: str | None = None,
) -> JsonValue:
    assert isinstance(fields, dict)
    answer = {} if declined is None else {"declined": declined}
    return {"id": finding_id, "reviewer": reviewer, **fields, **answer}


def without(fields: JsonValue, key: str) -> JsonValue:
    assert isinstance(fields, dict)
    return {k: v for k, v in fields.items() if k != key}


def load_fix_validator_case(
    folder: Path, role: dict[str, JsonValue], *, issue: bool = True
) -> RoleRuns:
    files = {
        "case.yaml": role_case_yaml(role),
        "place-files.sh": PLACE_FILES,
        "graders/role/01.md": ROLE_GRADER,
    }
    if issue:
        files["issue.md"] = "## Why\n\nThe game needs tiles.\n"
    write_case(folder, files)
    case = load_case(folder)
    assert case.role is not None
    return case.role


def test_fix_validator_gets_a_doc_reviewers_finding_and_its_decline(
    tmp_path: Path,
) -> None:
    role = load_fix_validator_case(
        tmp_path / "answers",
        {
            "name": "fix-validator",
            "findings_to_validate": [
                to_validate(
                    "R1-1",
                    doc_finding("important", "The spec deals no tiles."),
                    "doc-reviewer",
                    DECLINE_REASON,
                )
            ],
        },
    )

    [numbered] = role.findings_to_validate
    # TR-47: the finding with the reviewer that reported it, and the implementer's
    # reason for declining it.
    assert numbered.finding_id == "R1-1"
    assert numbered.finding.reviewer == "doc reviewer"
    assert role.answers.declined == {"R1-1": DECLINE_REASON}


IMPORTANT = to_validate("R1-1", finding("important", "Off by one."))


@pytest.mark.parametrize(
    ("role", "error"),
    [
        (
            {"name": "fix-validator"},
            r"has no findings_to_validate for the fix validator",
        ),
        (
            {
                "name": "fix-validator",
                "findings_to_validate": [IMPORTANT],
                "findings_to_check": [
                    to_check("R1-2", "quality-reviewer", quality_to_check("200?"))
                ],
            },
            r"has findings_to_check for the role fix-validator",
        ),
        (
            {
                "name": "fix-validator",
                "findings_to_validate": [IMPORTANT],
                "acceptance_test_files": ["tests/test_tiles.py"],
            },
            r"has acceptance_test_files for the role fix-validator",
        ),
        (
            {"name": "quality-reviewer", "findings_to_validate": [IMPORTANT]},
            r"has findings_to_validate for the role quality-reviewer",
        ),
        (
            {
                "name": "fact-checker",
                "findings_to_check": [
                    to_check("R1-2", "quality-reviewer", quality_to_check("200?"))
                ],
                "findings_to_validate": [IMPORTANT],
            },
            r"has findings_to_validate for the role fact-checker",
        ),
        (
            {"name": "implementer", "findings_to_validate": [IMPORTANT]},
            r"has findings_to_validate for the role implementer",
        ),
        (
            {
                "name": "fix-validator",
                "findings_to_validate": [
                    to_validate("R1-1", finding("nit", "The name is vague."))
                ],
            },
            r"finding to validate R1-1, with the mark nit",
        ),
        (
            {
                "name": "fix-validator",
                "findings_to_validate": [
                    to_validate("R1-1", finding("important", "Off."), "doc-reviewer")
                ],
            },
            r"finding to validate R1-1, which isn't a finding in the doc reviewer's",
        ),
        (
            {
                "name": "fix-validator",
                "findings_to_validate": [
                    to_validate(
                        "R1-1",
                        without(
                            labeled(doc_finding("important", "Vague."), "V1"),
                            "rewrite_reason",
                        ),
                        "doc-reviewer",
                    )
                ],
            },
            r"1 validation error for DocFinding\nrewrite_reason",
        ),
        (
            {"name": "fix-validator", "findings_to_validate": [IMPORTANT, IMPORTANT]},
            r"more than one finding to validate with the ID R1-1",
        ),
        (
            {
                "name": "fix-validator",
                "findings_to_validate": [
                    IMPORTANT,
                    to_validate("R2-1", finding("important", "Still off.")),
                ],
            },
            r"findings to validate from rounds 1 and 2",
        ),
    ],
    ids=[
        "no findings to validate",
        "findings to check for the fix validator",
        "acceptance test files for the fix validator",
        "findings to validate for a reviewer",
        "findings to validate for the fact checker",
        "findings to validate for the implementer",
        "not an important finding",
        "fields of another reviewer's finding",
        "V1 doc finding lacks a field",
        "repeated ID",
        "two rounds",
    ],
)
def test_fix_validator_case_whose_inputs_a_run_couldnt_give_fails_to_load(
    tmp_path: Path, role: dict[str, JsonValue], error: str
) -> None:
    # TR-47: an eval case can't set an input a run couldn't give the role.
    with pytest.raises(EvalCaseError, match=error):
        load_fix_validator_case(tmp_path / "answers", role)


def test_fix_validator_case_with_no_issue_fails_to_load(tmp_path: Path) -> None:
    with pytest.raises(EvalCaseError) as error:
        load_fix_validator_case(
            tmp_path / "answers",
            {"name": "fix-validator", "findings_to_validate": [IMPORTANT]},
            issue=False,
        )

    # TR-47: a run always starts the fix validator with the run's issue.
    assert "issue.md" in str(error.value)
