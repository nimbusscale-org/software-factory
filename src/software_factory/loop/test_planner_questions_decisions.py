import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.loop.conftest import doc_reviewer_turn, push_files_to
from software_factory.loop.planning import (
    PlannerQuestions,
    PlanningContext,
    PlanningOutcome,
    plan_blueprint,
)
from software_factory.loop.settings import project_settings
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PLANNER, PullRequestIssue
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

HEAD_BRANCH = "blueprint-route-planner"
BLUEPRINT = "docs/blueprints/route-planner.md"
DRAFT = (
    "# The route planner\n\n"
    "Plan a route between two towns. How far a day's drive goes is open.\n"
    "Where the routes are stored is open.\n"
)
SETTLED = DRAFT + "\nA day's drive is at most 500 km.\n"
ISSUE = PullRequestIssue(
    number=5101, body="Plan a road trip's route, a day's drive at a time."
)

QUESTION = "Where are the routes stored: on the phone or on the server?"
HOW_FAR: dict[str, JsonValue] = {
    "about": "How far a day's drive goes is open.",
    "unclear": "How far one day's drive can go.",
    "decision": "At most 500 km, as the trip spec's rest rule allows.",
}
WHICH_ROADS: dict[str, JsonValue] = {
    "about": "Plan a route between two towns.",
    "unclear": "Whether a route can take toll roads.",
    "decision": "It can, since no doc rules them out.",
}
IMPORTANT = "The blueprint adds a fuel cost the issue doesn't ask for."


def result(
    status: str,
    decisions: Sequence[JsonValue],
    asked: Sequence[str] = (),
) -> dict[str, JsonValue]:
    """A planner's result in the shape the issue's Design gives: `decisions` at the
    top level, and no `blueprint` field."""
    return {
        "status": status,
        "reason": "",
        "questions": list(asked),
        "decisions": list(decisions),
        "answers": [],
    }


def planner_turn(planned: dict[str, JsonValue], blueprint: str | None) -> RoleTurn:
    def play(cwd: Path) -> list[RawMessage]:
        if blueprint is not None:
            (cwd / BLUEPRINT).write_text(blueprint, encoding="utf-8")
        return [result_message(structured_output=planned, session_id="planner")]

    return RoleTurn(PLANNER, play)


def reviewer_turn(findings: Sequence[JsonValue]) -> RoleTurn:
    review: dict[str, JsonValue] = {
        "status": "done",
        "reason": "",
        "findings": list(findings),
        "verdict": None,
        "to_owner_reason": None,
    }

    def play(_cwd: Path) -> list[RawMessage]:
        return [result_message(structured_output=review, session_id="plan-reviewer")]

    return RoleTurn(PLAN_REVIEWER, play)


@pytest.fixture
def pull_request_remote(author: Path, remote: Path) -> Path:
    run_git("switch", "--quiet", "--create", HEAD_BRANCH, cwd=author)
    push_files_to(author, {BLUEPRINT: DRAFT}, HEAD_BRANCH)
    run_git("switch", "--quiet", "main", cwd=author)
    return remote


def plan(roles: ScriptedQuery, remote: Path, home: Path) -> PlanningOutcome:
    context = PlanningContext(
        remote=Remote(str(remote)),
        head_branch=HEAD_BRANCH,
        base_branch="main",
        blueprint=BLUEPRINT,
        issue=ISSUE,
        settings=project_settings(None),
        runner=RoleRunner(roles),
        role_users=FAKE_ROLE_USERS,
        issue_tool=fake_issue_tool(()),
        pull_request_tool=fake_pull_request_tool(()),
        home=home,
    )
    return asyncio.run(plan_blueprint(context))


def test_first_questions_keep_the_decisions_made_before_them(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [planner_turn(result("questions", [HOW_FAR], [QUESTION]), blueprint=SETTLED)]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-6.
    assert isinstance(outcome, PlannerQuestions)
    assert outcome.questions == [QUESTION]
    # FR-406-33: the loop keeps the decisions the planner handed back with its
    # questions.
    assert [d.model_dump() for d in outcome.decisions] == [HOW_FAR]


def test_questions_after_a_review_keep_the_decisions_handed_back_with_them(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    finding: JsonValue = {
        "problem": IMPORTANT,
        "reasons": "The issue asks only for the route.",
        "suggested_approach": None,
        "mark": "important",
    }
    roles = ScriptedQuery(
        [
            planner_turn(result("finished", [HOW_FAR]), blueprint=SETTLED),
            reviewer_turn([finding]),
            doc_reviewer_turn(),
            planner_turn(
                result("questions", [HOW_FAR, WHICH_ROADS], [QUESTION]), blueprint=None
            ),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-6.
    assert isinstance(outcome, PlannerQuestions)
    assert outcome.questions == [QUESTION]
    # FR-406-33: the loop keeps the decisions of the planner's questions result, not
    # those of its earlier finished one.
    assert [d.model_dump() for d in outcome.decisions] == [HOW_FAR, WHICH_ROADS]
