"""Tests that an eval's role run gives a reviewer no earlier findings, since a run
gives a reviewer one round."""

from pathlib import Path

import pytest
import yaml

from software_factory.evals.case import find_cases, load_case
from software_factory.evals.errors import EvalCaseError

REPO_ROOT = Path(__file__).parents[3]
LATER_ROUND = "quality-review-later-round"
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


def test_the_later_round_eval_case_is_gone_with_its_readme_row() -> None:
    cases = find_cases(REPO_ROOT / "evals" / "cases")
    readme = (REPO_ROOT / "evals" / "README.md").read_text(encoding="utf-8")

    # TR-47: the eval case that gives a reviewer its earlier findings is gone, with
    # its row in the eval cases' list.
    assert LATER_ROUND not in [c.name for c in cases]
    assert not (REPO_ROOT / "evals" / "cases" / LATER_ROUND).exists()
    assert f"`{LATER_ROUND}`" not in readme
