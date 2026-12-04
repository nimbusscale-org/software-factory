from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from software_factory.roles.plan_reviewer import PlanReviewerResult
from software_factory.roles.planner import PlannerResult

if TYPE_CHECKING:
    from pydantic import BaseModel


def every_field_required(model: type[BaseModel]) -> list[str]:
    """Each object in the model's JSON Schema whose fields aren't all required."""
    schema = model.model_json_schema()
    objects = [schema, *schema.get("$defs", {}).values()]
    return [
        str(o.get("title"))
        for o in objects
        if o.get("type") == "object"
        and set(o.get("properties", {})) != set(o.get("required", []))
    ]


def test_every_field_of_the_planner_result_is_required() -> None:
    # CS-8.
    assert every_field_required(PlannerResult) == []


def test_every_field_of_the_plan_reviewer_result_is_required() -> None:
    # CS-8.
    assert every_field_required(PlanReviewerResult) == []


def test_planner_hands_back_questions_for_the_owner() -> None:
    result = PlannerResult.model_validate(
        {
            "status": "questions",
            "questions": ["Which file format do the tiles use?"],
            "plan": None,
            "answers": [],
        }
    )

    # FR-132, FR-133.
    assert result.questions == ["Which file format do the tiles use?"]


def test_planner_hands_back_a_plan_with_its_answers_to_a_review() -> None:
    result = PlannerResult.model_validate(
        {
            "status": "plan",
            "questions": [],
            "plan": {
                "approach": "Draw each tile in the list's order.",
                "decisions": [
                    {
                        "about": "Show each tile.",
                        "unclear": "What an empty list shows.",
                        "decision": "An empty board.",
                    }
                ],
                "test_files": ["tests/test_tiles_shown.py"],
            },
            "answers": [
                {"point_id": "C1", "taken": True, "reason": ""},
                {"point_id": "C2", "taken": False, "reason": "The issue says so."},
            ],
        }
    )

    # FR-134.
    assert result.plan is not None
    assert result.plan.test_files == ["tests/test_tiles_shown.py"]
    # FR-144.
    assert [a.taken for a in result.answers] == [True, False]


def test_plan_reviewer_hands_back_concerns_and_a_verdict() -> None:
    result = PlanReviewerResult.model_validate(
        {
            "concerns": [
                {
                    "concern": "No test checks the empty list.",
                    "reasons": "The issue's second criterion is about it.",
                    "suggested_approach": "Add a test with an empty list.",
                    "minor": False,
                },
                {
                    "concern": "A test names no spec item.",
                    "reasons": "The test standards ask for one.",
                    "suggested_approach": None,
                    "minor": True,
                },
            ],
            "verdict": "to_owner",
            "to_owner_reason": "Only the owner can pick the file format.",
            "stopped_reason": None,
        }
    )

    # FR-142.
    assert [c.minor for c in result.concerns] == [False, True]
    # FR-146.
    assert result.verdict == "to_owner"


def test_plan_reviewer_verdict_is_passed_or_to_owner() -> None:
    # FR-146.
    with pytest.raises(ValidationError):
        PlanReviewerResult.model_validate(
            {
                "concerns": [],
                "verdict": "maybe",
                "to_owner_reason": None,
                "stopped_reason": None,
            }
        )
