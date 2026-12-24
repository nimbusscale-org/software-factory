"""Tests that a reviewer marks a finding to check only for a fact outside the repo."""

import pytest
from pydantic import ValidationError

from software_factory.roles.doc_reviewer import doc_reviewer
from software_factory.roles.quality_reviewer import UNCOMMITTED_CHANGES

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
