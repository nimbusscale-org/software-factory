"""Tests that an eval's role run gives a reviewer no earlier findings, since a run
gives a reviewer one round."""

from typing import TYPE_CHECKING

import pytest
import yaml

from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError

if TYPE_CHECKING:
    from pathlib import Path

GRADER = "---\ntype: llm\n---\n\nThe review says the total skips the last price.\n"
FINDING = {
    "id": "R1-1",
    "status": "given",
    "file": "prices.py",
    "line": 1,
    "label": "F1",
    "mark": "important",
    "problem": "The total skips the last price.",
}


def reviewer_case(folder: Path, role: dict[str, object]) -> Path:
    case_yaml = yaml.safe_dump(
        {
            "name": "reviewer-case",
            "description": "D.",
            "tier": "extended",
            "tags": [],
            "default": "role",
            "role": role,
        }
    )
    files = {
        "case.yaml": case_yaml,
        "place-files.sh": "git init -q -b main\n",
        "graders/role/01.md": GRADER,
    }
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    return folder


@pytest.mark.parametrize(
    ("reviewer", "earlier"),
    [("quality-reviewer", [FINDING]), ("doc-reviewer", [])],
)
def test_reviewer_case_with_earlier_findings_fails_to_load(
    tmp_path: Path, reviewer: str, earlier: list[dict[str, object]]
) -> None:
    folder = reviewer_case(
        tmp_path / "case", {"name": reviewer, "runs": 1, "earlier_findings": earlier}
    )

    with pytest.raises(EvalCaseError) as error:
        load_case(folder)

    # TR-47: a run gives a reviewer no earlier findings, so an eval case can't set
    # them.
    assert "earlier_findings" in str(error.value)
