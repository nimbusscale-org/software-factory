import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.github.fake_github import REPO
from software_factory.github.issue import read_issue
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    MAKEFILE_WITH_TEST,
    doc_reviewer_turn,
    fake_github,
    push_files,
)
from software_factory.loop.planning import (
    PlannerQuestions,
    PlanningContext,
    SettledPlan,
    UnsettledPlan,
    plan_issue,
)
from software_factory.loop.settings import run_settings
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PLANNER
from software_factory.roles.run import RoleFailedError, RoleRunner

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

PLANNER_SESSION = "planner-session"
REVIEWER_SESSION = "plan-reviewer-session"
NEEDS_TILES = "test -f TILES.md\n"
SPEC_EDIT = "**FR-1.** The game shall draw each tile.\n"
CONCERN = "No test checks an empty tile list."
DECLINE_REASON = "The issue leaves an empty tile list out of this work."
TO_OWNER = "Only the owner can choose the tiles' file format."

type Outcome = PlannerQuestions | SettledPlan | UnsettledPlan


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    return author


def planner_turn(
    files: Mapping[str, str],
    test_files: list[str],
    answers: list[JsonValue] | None = None,
) -> RoleTurn:
    """The planner writes `files` in its copy, and hands back a plan."""

    def play(cwd: Path) -> list[RawMessage]:
        for name, text in files.items():
            (cwd / name).parent.mkdir(parents=True, exist_ok=True)
            (cwd / name).write_text(text)
        plan: JsonValue = {
            "approach": "Write the tiles to TILES.md.",
            "decisions": [],
            "test_files": list(test_files),
        }
        result: JsonValue = {
            "status": "plan",
            "questions": [],
            "plan": plan,
            "answers": list(answers or []),
        }
        return [result_message(structured_output=result, session_id=PLANNER_SESSION)]

    return RoleTurn(PLANNER, play)


def declines(point_id: str) -> JsonValue:
    return {"point_id": point_id, "taken": False, "reason": DECLINE_REASON}


def reviewer_turn(
    concerns: list[str],
    verdict: str | None = None,
    to_owner_reason: str | None = None,
    *,
    minor: bool = False,
) -> RoleTurn:
    result: JsonValue = {
        "concerns": [
            {
                "concern": concern,
                "reasons": "The issue's second criterion is about it.",
                "suggested_approach": None,
                "minor": minor,
            }
            for concern in concerns
        ],
        "verdict": verdict,
        "to_owner_reason": to_owner_reason,
        "stopped_reason": None,
    }
    return RoleTurn(
        PLAN_REVIEWER,
        lambda _: [
            result_message(structured_output=result, session_id=REVIEWER_SESSION)
        ],
    )


def plan(roles: ScriptedQuery, remote: Path, home: Path) -> Outcome:
    async def planned() -> Outcome:
        issue = await read_issue(fake_github(), REPO, ISSUE_NUMBER)
        context = PlanningContext(
            issue=issue,
            remote=Remote(str(remote)),
            acceptance=None,
            settings=run_settings(None, None),
            runner=RoleRunner(roles),
            role_users=FAKE_ROLE_USERS,
            issue_tool=fake_issue_tool(()),
            pull_request_tool=fake_pull_request_tool(()),
            home=home,
        )
        return await plan_issue(context)

    return asyncio.run(planned())


def test_planner_questions_end_the_planning_phase(remote: Path, tmp_path: Path) -> None:
    question = "Which file format do the tiles use?"
    result: JsonValue = {
        "status": "questions",
        "questions": [question],
        "plan": None,
        "answers": [],
    }
    roles = ScriptedQuery(
        [RoleTurn(PLANNER, lambda _: [result_message(structured_output=result)])]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-132.
    assert outcome == PlannerQuestions(questions=[question])
    assert roles.prompts_of(PLAN_REVIEWER) == []


def test_plan_the_second_review_passes_is_settled(remote: Path, tmp_path: Path) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(
                {
                    "tests/needs_tiles.sh": NEEDS_TILES,
                    "docs/functional-spec.md": SPEC_EDIT,
                },
                ["tests/needs_tiles.sh"],
            ),
            reviewer_turn([CONCERN]),
            doc_reviewer_turn(),
            planner_turn({}, ["tests/needs_tiles.sh"], [declines("C1-1")]),
            reviewer_turn([], verdict="passed"),
            doc_reviewer_turn(),
        ]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-148.
    assert isinstance(outcome, SettledPlan)
    assert outcome.test_files == {"tests/needs_tiles.sh": NEEDS_TILES}
    assert "+**FR-1.** The game shall draw each tile." in outcome.spec_diff
    [declined] = outcome.declined
    assert CONCERN in declined.point
    assert declined.reason == DECLINE_REASON
    # FR-144: the planner gets the first review's concern.
    assert CONCERN in roles.prompts_of(PLANNER)[1]
    # FR-145: the second review gets the planner's answers, with their reasons.
    assert DECLINE_REASON in roles.prompts_of(PLAN_REVIEWER)[1]
    # TD-67, TD-68.
    assert roles.options_of(PLANNER)[1].resume == PLANNER_SESSION
    assert roles.options_of(PLAN_REVIEWER)[1].resume == REVIEWER_SESSION


def test_concerns_from_the_second_review_go_to_the_planner_with_no_third_review(
    remote: Path, tmp_path: Path
) -> None:
    second = "The test's name doesn't say it checks the order."
    roles = ScriptedQuery(
        [
            planner_turn(
                {"tests/needs_tiles.sh": NEEDS_TILES}, ["tests/needs_tiles.sh"]
            ),
            reviewer_turn([CONCERN]),
            planner_turn({}, ["tests/needs_tiles.sh"], [declines("C1-1")]),
            reviewer_turn([second], verdict="passed", minor=True),
            planner_turn({}, ["tests/needs_tiles.sh"], [declines("C2-1")]),
        ]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-148.
    assert isinstance(outcome, SettledPlan)
    assert second in roles.prompts_of(PLANNER)[2]
    assert len(roles.prompts_of(PLAN_REVIEWER)) == 2


def test_plan_the_second_review_doesnt_pass_is_unsettled(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(
                {"tests/needs_tiles.sh": NEEDS_TILES}, ["tests/needs_tiles.sh"]
            ),
            reviewer_turn([CONCERN]),
            planner_turn({}, ["tests/needs_tiles.sh"], [declines("C1-1")]),
            reviewer_turn([], verdict="to_owner", to_owner_reason=TO_OWNER),
        ]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-147.
    assert isinstance(outcome, UnsettledPlan)
    assert outcome.reason == TO_OWNER
    assert len(roles.prompts_of(PLANNER)) == 2


def test_test_file_that_passes_on_the_default_branch_goes_back_to_the_planner(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn({"tests/tiles.sh": "exit 0\n"}, ["tests/tiles.sh"]),
            planner_turn({"tests/tiles.sh": NEEDS_TILES}, ["tests/tiles.sh"]),
            reviewer_turn([CONCERN]),
            planner_turn({}, ["tests/tiles.sh"], [declines("C1-1")]),
            reviewer_turn([], verdict="passed"),
        ]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-137, FR-138.
    assert "tests/tiles.sh" in roles.prompts_of(PLANNER)[1]
    assert roles.options_of(PLANNER)[1].resume == PLANNER_SESSION
    assert isinstance(outcome, SettledPlan)
    assert outcome.test_files == {"tests/tiles.sh": NEEDS_TILES}


def test_test_file_that_still_passes_aborts_the_planners_job(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn({"tests/tiles.sh": "exit 0\n"}, ["tests/tiles.sh"]),
            planner_turn({}, ["tests/tiles.sh"]),
        ]
    )

    # FR-139.
    with pytest.raises(RoleFailedError, match=r"tests/tiles\.sh"):
        plan(roles, remote, tmp_path / "home")
    assert roles.prompts_of(PLAN_REVIEWER) == []
