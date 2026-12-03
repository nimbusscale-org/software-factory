from pathlib import Path

import pytest
from pydantic import ValidationError

from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import (
    REVIEW_TARGET_PLACEHOLDER,
    UNCOMMITTED_CHANGES,
    QualityReviewerResult,
    fill_review_target,
    quality_reviewer,
)

RUBRIC_FILE = Path(__file__).parent.parent / "prompts" / "review-rubric.md"
RUBRIC = RUBRIC_FILE.read_text(encoding="utf-8")

FINDING = {
    "file": "src/trip.py",
    "line": 12,
    "label": "F1",
    "mark": "important",
    "problem": "A trip of 15 days saves.",
    "failure_case": "Save a trip of 15 days.",
    "label_reason": "The app does the wrong thing in normal use.",
}


def test_prompt_names_the_review_target_on_its_first_line() -> None:
    prompt = quality_reviewer(UNCOMMITTED_CHANGES).prompt

    # TD-29: the prompt reviews the changes not yet committed.
    assert prompt.splitlines()[0] == "Review target: the changes not yet committed"
    assert REVIEW_TARGET_PLACEHOLDER not in prompt


def test_prompt_ends_with_the_review_rubric() -> None:
    prompt = quality_reviewer(UNCOMMITTED_CHANGES).prompt

    # TD-34.
    assert prompt.endswith(RUBRIC[RUBRIC.index("# Review rubric\n") :])
    assert "review-rubric.md" not in prompt
    # TD-34: the prompt leaves out the rubric's top comment.
    assert "<!--" not in prompt


def test_is_a_different_agent_from_the_implementer() -> None:
    reviewer = quality_reviewer(UNCOMMITTED_CHANGES)

    # FR-3.
    assert reviewer.name != IMPLEMENTER.name
    assert reviewer.prompt != IMPLEMENTER.prompt


def test_has_no_tool_that_edits() -> None:
    tools = quality_reviewer(UNCOMMITTED_CHANGES).tools

    # TR-36.
    assert not {"Edit", "Write", "NotebookEdit"} & set(tools)


def test_result_needs_the_dropped_list_even_when_its_empty() -> None:
    # FR-84, CS-8.
    with pytest.raises(ValidationError, match="dropped"):
        QualityReviewerResult.model_validate(
            {"status": "done", "reason": "No findings.", "findings": []}
        )


@pytest.mark.parametrize("mark", ["important", "pre_existing", "nit", "to_check"])
def test_finding_takes_each_mark(mark: str) -> None:
    result = QualityReviewerResult.model_validate(
        {
            "status": "done",
            "reason": "1 finding.",
            "findings": [{**FINDING, "mark": mark}],
            "dropped": [],
        }
    )

    # FR-82.
    assert result.findings[0].mark == mark


def test_finding_refuses_any_other_mark() -> None:
    # FR-82.
    with pytest.raises(ValidationError, match="mark"):
        QualityReviewerResult.model_validate(
            {
                "status": "done",
                "reason": "1 finding.",
                "findings": [{**FINDING, "mark": "blocker"}],
                "dropped": [],
            }
        )


def test_dropped_candidate_takes_only_the_two_reasons() -> None:
    schema = QualityReviewerResult.model_json_schema()

    dropped_as = schema["$defs"]["DroppedCandidate"]["properties"]["dropped_as"]
    # FR-82, FR-83, FR-84.
    assert dropped_as["enum"] == ["false_claim", "older_note", "earlier_finding"]


@pytest.mark.parametrize(
    "template",
    ["Review target:\n", "Review target: {{review_target}} {{review_target}}"],
)
def test_refuses_a_prompt_without_one_review_target_placeholder(template: str) -> None:
    # TD-29: a reviewer's prompt names its review target once.
    with pytest.raises(ValueError, match="once"):
        fill_review_target(template, UNCOMMITTED_CHANGES)
