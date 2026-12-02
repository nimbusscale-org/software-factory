from typing import TYPE_CHECKING

import pytest

from software_factory.evals.errors import EvalCaseError
from software_factory.evals.test_earlier_findings import (
    earlier,
    labeled,
    load_role_case,
    without,
)
from software_factory.loop.conftest import doc_finding, doc_to_check, finding

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue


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
        (
            {
                "name": "quality-reviewer",
                "earlier_findings": [
                    earlier("R1-1", "given", finding("pre_existing", "No test."))
                ],
            },
            (
                r"later-round/case\.yaml has the earlier finding R1-1, with the status"
                r" given and the mark pre_existing"
            ),
        ),
        (
            {
                "name": "doc-reviewer",
                "earlier_findings": [
                    earlier("R1-1", "declined", doc_to_check("The count may be off."))
                ],
            },
            r"earlier finding R1-1, with the status declined and the mark to_check",
        ),
        (
            {
                "name": "quality-reviewer",
                "earlier_findings": [
                    earlier("R1-1", "not_given", finding("important", "Off by one."))
                ],
            },
            r"earlier finding R1-1, with the status not_given and the mark important",
        ),
        (
            {
                "name": "quality-reviewer",
                "earlier_findings": [
                    earlier("R2-1", "given", finding("important", "Off by one.")),
                    earlier("R2-2", "not_given", finding("nit", "Vague.")),
                ],
            },
            (
                r"earlier finding R2-2, with the status not_given and the mark nit\."
                r" Round 2 has an important finding"
            ),
        ),
        (
            {
                "name": "doc-reviewer",
                "earlier_findings": [
                    earlier(
                        "R1-1",
                        "given",
                        without(
                            labeled(doc_finding("nit", "Vague."), "V1"),
                            "rewrite_reason",
                        ),
                    )
                ],
            },
            r"1 validation error for DocFinding\nrewrite_reason",
        ),
    ],
    ids=[
        "lacks a required field",
        "fields of another role's finding",
        "status not listed",
        "ID not a run's",
        "repeated ID",
        "given with a mark a run doesn't give",
        "declined finding to check",
        "important not given",
        "nit not given from a round that gave nits",
        "V1 doc finding lacks a field",
    ],
)
def test_role_case_whose_earlier_finding_isnt_valid_fails_to_load(
    tmp_path: Path, role: dict[str, JsonValue], error: str
) -> None:
    # TR-47: an eval case can't set an earlier finding a run couldn't give the role.
    with pytest.raises(EvalCaseError, match=error):
        load_role_case(tmp_path / "later-round", role)
