from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import MAKEFILE_WITH_TEST, push_files
from software_factory.loop.planning import PlannerQuestions, SettledPlan
from software_factory.loop.test_planning_loop import (
    CONCERN,
    DECLINE_REASON,
    NEEDS_TILES,
    declines,
    plan,
    planner_turn,
    reviewer_turn,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PLANNER
from software_factory.roles.run import RoleFailedError

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

TILES_TEST = {"tests/tiles.sh": NEEDS_TILES}


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    return author


def test_plan_with_no_concern_is_settled_with_no_second_review(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [planner_turn(TILES_TEST, list(TILES_TEST)), reviewer_turn([])]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-145: with no concern, the planner has nothing to answer, so no second review
    # follows.
    assert isinstance(outcome, SettledPlan)
    assert outcome.test_files == TILES_TEST
    assert outcome.declined == []
    assert len(roles.prompts_of(PLAN_REVIEWER)) == 1
    assert len(roles.prompts_of(PLANNER)) == 1


def test_unanswered_concern_aborts_the_planners_job(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(TILES_TEST, list(TILES_TEST)),
            reviewer_turn([CONCERN, "A second concern."]),
            planner_turn({}, list(TILES_TEST), [declines("C1-1")]),
        ]
    )

    # FR-144, FR-148: the planner answers each concern.
    with pytest.raises(RoleFailedError, match="C1-2"):
        plan(roles, remote, tmp_path / "home")
    assert len(roles.prompts_of(PLAN_REVIEWER)) == 1


def test_second_review_with_no_verdict_aborts_the_plan_reviewers_job(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(TILES_TEST, list(TILES_TEST)),
            reviewer_turn([CONCERN]),
            planner_turn({}, list(TILES_TEST), [declines("C1-1")]),
            reviewer_turn([]),
        ]
    )

    # FR-146: the second review passes the plan or sends it to the owner.
    with pytest.raises(RoleFailedError, match="no verdict"):
        plan(roles, remote, tmp_path / "home")


def test_planner_questions_in_answer_to_a_review_end_the_planning_phase(
    remote: Path, tmp_path: Path
) -> None:
    question = "Which file format do the tiles use?"
    result: JsonValue = {
        "status": "questions",
        "questions": [question],
        "plan": None,
        "answers": [],
    }
    roles = ScriptedQuery(
        [
            planner_turn(TILES_TEST, list(TILES_TEST)),
            reviewer_turn([CONCERN]),
            RoleTurn(PLANNER, lambda _: [result_message(structured_output=result)]),
        ]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-132.
    assert outcome == PlannerQuestions(questions=[question])
    assert len(roles.prompts_of(PLAN_REVIEWER)) == 1


def test_second_review_gets_the_plan_as_the_planner_answered_it(
    remote: Path, tmp_path: Path
) -> None:
    takes: JsonValue = {"point_id": "C1-1", "taken": True, "reason": ""}
    seen: list[list[str]] = []

    def second_review(cwd: Path) -> list[RawMessage]:
        seen.append(sorted(path.name for path in (cwd / "tests").iterdir()))
        return reviewer_turn([], verdict="passed").play(cwd)

    roles = ScriptedQuery(
        [
            planner_turn(TILES_TEST, list(TILES_TEST)),
            reviewer_turn([CONCERN]),
            planner_turn({"tests/more.sh": NEEDS_TILES}, ["tests/more.sh"], [takes]),
            RoleTurn(PLAN_REVIEWER, second_review),
        ]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-145: the planner's answer, and the plan as it stands after it.
    second = roles.prompts_of(PLAN_REVIEWER)[1]
    assert "### C1-1, taken by the planner" in second
    assert "`tests/more.sh`" in second
    assert DECLINE_REASON not in second
    # TR-56: the plan reviewer's copy holds only the plan's test files.
    assert seen == [["more.sh"]]
    assert isinstance(outcome, SettledPlan)
    assert outcome.test_files == {"tests/more.sh": NEEDS_TILES}
    assert outcome.declined == []
