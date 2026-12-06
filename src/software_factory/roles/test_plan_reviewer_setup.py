import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.definition import RoleDefinition, role_options
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import (
    PLAN_REVIEWER,
    PlanReviewerResult,
    plan_reviewer,
)
from software_factory.roles.quality_reviewer import review_rubric
from software_factory.roles.run import RoleRunner
from software_factory.roles.views import VIEWS_FOLDER, role_views

if TYPE_CHECKING:
    from pydantic import JsonValue

COPY = Path("/work/plan-review")
SESSION = "11111111-2222-3333-4444-555555555555"
REVIEW: dict[str, JsonValue] = {
    "status": "done",
    "reason": "",
    "findings": [],
    "verdict": None,
    "to_owner_reason": None,
}


def a_plan_reviewer() -> RoleDefinition[PlanReviewerResult]:
    return plan_reviewer(fake_issue_tool(()), fake_pull_request_tool(()))


def test_plan_reviewer_is_a_role_of_its_own() -> None:
    definition = a_plan_reviewer()

    # FR-406-7: it has its own name and its own result, apart from the planner's.
    assert PLAN_REVIEWER == "plan reviewer"
    assert definition.name == PLAN_REVIEWER
    assert definition.result_model is PlanReviewerResult


def test_plan_reviewers_prompt_holds_its_own_guide_not_the_review_rubric() -> None:
    # TD-406-1.
    assert review_rubric() not in a_plan_reviewer().prompt


def test_plan_reviewer_reads_the_projects_issues_and_prs_and_the_web() -> None:
    options = role_options(a_plan_reviewer(), COPY, session_id=None)

    # TR-406-2, TD-406-2.
    assert "mcp__workflow__read_issue" in options.allowed_tools
    assert "mcp__workflow__read_pull_request" in options.allowed_tools
    assert {"WebSearch", "WebFetch"} <= set(options.tools or [])


def test_plan_reviewer_changes_no_file() -> None:
    options = role_options(a_plan_reviewer(), COPY, session_id=None)

    # TR-406-2: it reads its copy, and changes nothing.
    assert not {"Edit", "Write", "NotebookEdit"} & set(options.tools or [])
    assert not {"Edit", "Write", "NotebookEdit"} & set(options.allowed_tools)


def test_plan_reviewer_uses_the_one_hour_prompt_cache() -> None:
    options = role_options(a_plan_reviewer(), COPY, session_id=None)

    # TD-410-1: the workflow resumes it for its second review.
    assert options.env["CLAUDE_CODE_PROMPT_CACHE_TTL"] == "1h"


def test_plan_reviewer_resumes_its_session_for_its_second_review() -> None:
    query = FakeQuery([[result_message(structured_output=REVIEW)] for _ in range(2)])
    runner = RoleRunner(query)
    definition = a_plan_reviewer()

    async def run() -> None:
        first = await runner.start(
            definition, "Review the PR's changes.", COPY, FAKE_ROLE_USERS.plan_reviewer
        )
        await runner.resume(first, definition, "Review the planner's answers.", COPY)

    asyncio.run(run())

    # TD-406-4.
    assert [options.resume for options in query.options] == [None, SESSION]


def test_plan_reviewers_turn_budget_is_its_own_setting() -> None:
    # FR-528-2.
    assert (
        a_plan_reviewer().turn_budget
        == factory_config().settings.turn_budgets.plan_reviewer
    )


def test_plan_reviewers_view_file_matches_the_code() -> None:
    saved = (VIEWS_FOLDER / "plan-reviewer.view.md").read_text(encoding="utf-8")

    # CS-6.
    assert saved == role_views()["plan-reviewer.view.md"]
