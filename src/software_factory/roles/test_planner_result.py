import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.planner import PlannerResult, planner
from software_factory.roles.run import RoleFailedError, RoleRunner

if TYPE_CHECKING:
    from pydantic import BaseModel, JsonValue

QUESTION = "Which store keeps the tiles: the disk or the browser's cache?"

DECISION: dict[str, JsonValue] = {
    "about": "Cache each tile for a while.",
    "unclear": "How long a tile stays in the cache.",
    "decision": "A day, as long as the map keeps its data.",
}

TAKEN: dict[str, JsonValue] = {"finding_id": "P1-1", "taken": True, "reason": ""}

DECLINED: dict[str, JsonValue] = {
    "finding_id": "P1-2",
    "taken": False,
    "reason": "The issue's owner chose the disk, in its third comment.",
}


def questions(*asked: str) -> dict[str, JsonValue]:
    return {
        "status": "questions",
        "reason": "",
        "questions": list(asked),
        "blueprint": None,
        "answers": [],
    }


def finished(
    decisions: list[JsonValue], answers: list[JsonValue]
) -> dict[str, JsonValue]:
    return {
        "status": "finished",
        "reason": "",
        "questions": [],
        "blueprint": {"decisions": decisions},
        "answers": answers,
    }


def run_planner(result: dict[str, JsonValue]) -> PlannerResult:
    """Runs the planner with its fake tools, and has it hand back `result`."""
    definition = planner(fake_issue_tool(()), fake_pull_request_tool(()))
    runner = RoleRunner(FakeQuery([[result_message(structured_output=result)]]))
    outcome = asyncio.run(
        runner.start(
            definition,
            "Finish the blueprint.",
            Path("/work/plan"),
            FAKE_ROLE_USERS.planner,
        )
    )
    return outcome.result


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


def test_planner_hands_back_questions_for_the_owner() -> None:
    result = run_planner(questions(QUESTION))

    # FR-406-6.
    assert result.status == "questions"
    assert result.questions == [QUESTION]


def test_planner_hands_back_the_blueprint_as_finished_with_its_decisions() -> None:
    result = run_planner(finished([DECISION], []))

    # FR-406-4, FR-406-33: each decision on an open point, with the text it's about
    # and what was unclear.
    assert result.status == "finished"
    assert result.blueprint is not None
    [decision] = result.blueprint.decisions
    assert decision.about == "Cache each tile for a while."
    assert decision.unclear == "How long a tile stays in the cache."
    assert decision.decision.startswith("A day")


def test_planner_answers_each_finding_it_got() -> None:
    result = run_planner(finished([DECISION], [TAKEN, DECLINED]))

    # FR-406-12: it takes or declines each finding, with its reason.
    assert [(a.finding_id, a.taken) for a in result.answers] == [
        ("P1-1", True),
        ("P1-2", False),
    ]
    assert result.answers[1].reason == DECLINED["reason"]


@pytest.mark.parametrize(
    "result",
    [
        pytest.param(questions(), id="questions-with-none"),
        pytest.param(
            {**questions(QUESTION), "blueprint": {"decisions": []}}, id="both"
        ),
        pytest.param({**finished([], []), "blueprint": None}, id="finished-with-none"),
        pytest.param({**finished([], []), "questions": [QUESTION]}, id="finished-too"),
    ],
)
def test_result_whose_status_doesnt_fit_its_fields_aborts_the_job(
    result: dict[str, JsonValue],
) -> None:
    # TR-30.
    with pytest.raises(RoleFailedError):
        run_planner(result)


def test_planner_that_stopped_aborts_the_job() -> None:
    stopped = {
        **questions(),
        "status": "stopped",
        "reason": "The doc check script failed to run: No such file.",
    }

    # TR-31.
    with pytest.raises(RoleFailedError, match="The doc check script failed to run"):
        run_planner(stopped)
