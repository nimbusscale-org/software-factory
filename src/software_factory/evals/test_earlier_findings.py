from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
import yaml

from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.test_case import PLACE_FILES, ROLE_GRADER, write_case
from software_factory.loop.conftest import (
    doc_finding,
    doc_question,
    doc_to_check,
    finding,
)
from software_factory.loop.findings import (
    doc_reviewer_findings,
    quality_reviewer_findings,
)
from software_factory.roles.doc_reviewer import DocReviewerResult
from software_factory.roles.quality_reviewer import QualityReviewerResult

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.evals.case import RoleRuns
    from software_factory.github.pull_request import ReviewerFinding


def role_case_yaml(role: dict[str, JsonValue]) -> str:
    return yaml.safe_dump(
        {
            "name": "later-round",
            "description": "D.",
            "tags": [],
            "default": "role",
            "role": role,
        }
    )


def earlier(finding_id: str, status: str, fields: JsonValue) -> JsonValue:
    assert isinstance(fields, dict)
    return {"id": finding_id, "status": status, **fields}


def without(fields: JsonValue, key: str) -> JsonValue:
    assert isinstance(fields, dict)
    return {k: v for k, v in fields.items() if k != key}


def in_message(findings: Iterable[ReviewerFinding]) -> list[ReviewerFinding]:
    """The findings without where each is in its result, which a reviewer's message
    leaves out."""
    return [replace(f, in_result="") for f in findings]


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


def test_role_runs_earlier_findings_and_acceptance_test_files_load(
    tmp_path: Path,
) -> None:
    fields = [
        finding("important", "The total skips the last price."),
        finding("nit", "The loop's name is vague."),
        finding("pre_existing", "The cart has no test."),
    ]
    role = load_role_case(
        tmp_path / "later-round",
        {
            "name": "quality-reviewer",
            "earlier_findings": [
                earlier("R1-1", "declined", fields[0]),
                earlier("R1-2", "given", fields[1]),
                earlier("R1-3", "not_given", fields[2]),
            ],
            "acceptance_test_files": ["tests/test_total.py"],
        },
    )

    result = QualityReviewerResult.model_validate(
        {"status": "done", "reason": "", "findings": fields, "dropped": []}
    )
    # TR-47: each earlier finding is in the form a run turns the role's result into.
    assert in_message(e.numbered.finding for e in role.earlier_findings) == (
        in_message(quality_reviewer_findings(result))
    )
    assert [(e.numbered.finding_id, e.status) for e in role.earlier_findings] == [
        ("R1-1", "declined"),
        ("R1-2", "given"),
        ("R1-3", "not_given"),
    ]
    assert role.acceptance_test_files == ("tests/test_total.py",)


def test_doc_reviewers_earlier_findings_of_each_kind_load(tmp_path: Path) -> None:
    kinds = {
        "findings": doc_finding("important", "The spec deals no tiles."),
        "to_check": doc_to_check("The tile count may not match the notes."),
        "questions": doc_question("How many tiles each player gets."),
    }
    role = load_role_case(
        tmp_path / "later-round",
        {
            "name": "doc-reviewer",
            "earlier_findings": [
                earlier(f"R1-{place}", "not_given", fields)
                for place, fields in enumerate(kinds.values(), start=1)
            ],
        },
    )

    result = DocReviewerResult.model_validate(
        {"status": "done", "reason": "", "dropped": []}
        | {kind: [fields] for kind, fields in kinds.items()}
    )
    # TR-47: each earlier finding is in the form a run turns the role's result into,
    # whichever kind of finding it is.
    assert in_message(e.numbered.finding for e in role.earlier_findings) == (
        in_message(doc_reviewer_findings(result))
    )


def test_role_case_that_sets_no_earlier_inputs_gives_the_role_none(
    tmp_path: Path,
) -> None:
    role = load_role_case(tmp_path / "first-round", {"name": "quality-reviewer"})

    # TR-47: the role starts as in a run's first round.
    assert role.earlier_findings == ()
    assert role.acceptance_test_files == ()


@pytest.mark.parametrize(
    ("role", "error"),
    [
        (
            {
                "name": "quality-reviewer",
                "earlier_findings": [
                    earlier(
                        "R1-1",
                        "given",
                        without(finding("nit", "Vague."), "failure_case"),
                    )
                ],
            },
            (
                r"later-round/case\.yaml has the earlier finding R1-1, which isn't a"
                r" finding in the quality reviewer's result schema:(.|\n)*failure_case"
            ),
        ),
        (
            {
                "name": "doc-reviewer",
                "earlier_findings": [
                    earlier("R2-1", "given", finding("nit", "A doc finding."))
                ],
            },
            (
                r"earlier finding R2-1, which isn't a finding in the doc reviewer's"
                r" result schema:(.|\n)*rewrite"
            ),
        ),
        (
            {
                "name": "quality-reviewer",
                "earlier_findings": [
                    earlier("R1-1", "fixed", finding("nit", "Vague."))
                ],
            },
            (
                r"later-round/case\.yaml isn't a valid case\.yaml:"
                r"(.|\n)*earlier_findings\.0\.status"
            ),
        ),
        (
            {
                "name": "quality-reviewer",
                "earlier_findings": [earlier("1-1", "given", finding("nit", "V."))],
            },
            (
                r"later-round/case\.yaml isn't a valid case\.yaml:"
                r"(.|\n)*earlier_findings\.0\.id"
            ),
        ),
        (
            {
                "name": "quality-reviewer",
                "earlier_findings": [
                    earlier("R1-1", "given", finding("nit", "Vague.")),
                    earlier("R1-1", "declined", finding("nit", "Long.")),
                ],
            },
            (
                r"later-round/case\.yaml has more than one earlier finding with the ID"
                r" R1-1"
            ),
        ),
    ],
    ids=[
        "lacks a required field",
        "fields of another role's finding",
        "status not listed",
        "ID not a run's",
        "repeated ID",
    ],
)
def test_role_case_whose_earlier_finding_isnt_valid_fails_to_load(
    tmp_path: Path, role: dict[str, JsonValue], error: str
) -> None:
    # TR-47: the error names the eval case and the problem.
    with pytest.raises(EvalCaseError, match=error):
        load_role_case(tmp_path / "later-round", role)
