"""Tests that a reviewer marks a finding to check only for a fact outside the repo."""

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from software_factory.roles.doc_reviewer import doc_reviewer
from software_factory.roles.quality_reviewer import UNCOMMITTED_CHANGES

PROMPTS = Path(__file__).parent.parent / "prompts"
RUBRIC_FILE = PROMPTS / "review-rubric.md"
ROLES = Path(__file__).parent

A_TO_CHECK = {
    "file": "docs/functional-spec.md",
    "line": 12,
    "label": "V1",
    "mark": "to_check",
    "problem": "The item names an API limit the repo can't confirm.",
    "what_to_check": "The API's docs for its rate limit.",
}

A_QUESTION = {
    "file": "docs/functional-spec.md",
    "line": 20,
    "label": "V2",
    "mark": "to_check",
    "source_text": "Retry a failed call.",
    "unclear": "Nothing says how many times.",
    "suggested_answer": "Three times.",
}


def check_labels(text: str) -> list[str]:
    """The labels whose row in a label table of `text` gives their kind as Check."""
    return re.findall(r"^\| (\S+) \| Check \|", text, flags=re.MULTILINE)


def mark_table(rubric: str) -> list[list[str]]:
    """The cells of each row of the rubric's table from a label to a mark."""
    section = rubric[rubric.index("## From a label to a mark") :]
    rows = []
    for line in section.splitlines()[1:]:
        if line.startswith("## "):
            break
        if line.startswith("|") and not line.startswith("|---"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows


def doc_reviewer_result(**lists: list[dict[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {
        "status": "done",
        "reason": "1 to check and 0 dropped.",
        "findings": [],
        "mismatches": [],
        "to_check": [],
        "dropped": [],
    }
    result.update(lists)
    return result


def test_the_rubric_has_one_label_to_check_a_fact_outside_the_repo() -> None:
    rubric = RUBRIC_FILE.read_text(encoding="utf-8")

    # FR-596-1: only a possible problem that turns on a fact outside the repo is
    # a finding to check, so V1 is the rubric's only label of that kind, and V2,
    # a choice for the owner, is gone.
    assert check_labels(rubric) == ["V1"]
    assert "**V2: " not in rubric


def test_the_rubric_marks_only_v1_as_a_finding_to_check() -> None:
    rows = mark_table(RUBRIC_FILE.read_text(encoding="utf-8"))
    to_check = [row for row in rows if "Finding to check" in row[1:]]

    # FR-596-1: a finding to check, whether or not the work caused it, comes only
    # from the label for a fact outside the repo.
    assert len(to_check) == 1
    [row] = to_check
    assert "V1" in row[0]
    assert "V2" not in row[0]
    assert row[1:] == ["Finding to check", "Finding to check"]


def test_each_view_file_that_shows_the_rubric_has_no_v2() -> None:
    views = [
        path
        for path in sorted(ROLES.glob("*.view.md"))
        if "# Review rubric" in path.read_text(encoding="utf-8")
    ]

    # FR-596-1, CS-6: each view file shows the rubric as the role's prompt gives
    # it, with V1 as its only label to check.
    assert views
    for path in views:
        assert check_labels(path.read_text(encoding="utf-8")) == ["V1"], path.name


def test_the_doc_reviewers_prompt_asks_for_no_v2_and_no_questions() -> None:
    prompt = doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False).prompt
    yours = re.search(r"Yours\s+are\s+([^.]*)\.", prompt)

    # FR-596-1: the doc reviewer no longer raises a choice for the owner, so V2 is
    # not one of its labels, and its result has no list of questions.
    assert yours is not None
    assert "V1" in yours.group(1)
    assert not re.search(r"\bV2\b", yours.group(1))
    assert "`questions`" not in prompt


def test_the_doc_reviewers_result_has_no_questions() -> None:
    result_model = doc_reviewer(
        UNCOMMITTED_CHANGES, has_parent_issue=False
    ).result_model

    # FR-596-1: a result with a V1 finding to check and no `questions` list is
    # whole.
    result = result_model.model_validate(doc_reviewer_result(to_check=[A_TO_CHECK]))
    assert result.to_check[0].label == "V1"

    # FR-596-1: the result takes no V2 finding, in a list of its own or among the
    # findings to check.
    with pytest.raises(ValidationError):
        result_model.model_validate(doc_reviewer_result(questions=[A_QUESTION]))
    with pytest.raises(ValidationError):
        result_model.model_validate(
            doc_reviewer_result(to_check=[{**A_TO_CHECK, "label": "V2"}])
        )
