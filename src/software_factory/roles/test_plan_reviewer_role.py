from pathlib import Path

from software_factory.config import factory_config
from software_factory.roles.definition import OPUS, RoleDefinition, role_options
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import (
    PLAN_REVIEWER,
    PlanReviewerResult,
    plan_reviewer,
)
from software_factory.roles.quality_reviewer import review_rubric
from software_factory.roles.views import VIEWS_FOLDER, role_views


def a_plan_reviewer() -> RoleDefinition[PlanReviewerResult]:
    return plan_reviewer(fake_issue_tool(()), fake_pull_request_tool(()))


def test_plan_reviewer_is_a_role_of_its_own_on_opus() -> None:
    definition = a_plan_reviewer()

    # AD-8.
    assert definition.model == OPUS
    # FR-140.
    assert definition.name == PLAN_REVIEWER
    # FR-142, FR-146: it hands back its concerns, and a verdict in a second review.
    assert definition.result_model is PlanReviewerResult


def test_plan_reviewer_prompt_holds_its_own_guide_not_the_review_rubric() -> None:
    # TD-64.
    assert review_rubric() not in a_plan_reviewer().prompt


def test_plan_reviewer_reads_the_projects_issues_and_prs_and_the_web() -> None:
    options = role_options(a_plan_reviewer(), Path("/review"), session_id=None)

    # TR-56, TD-66.
    assert "mcp__workflow__read_issue" in options.allowed_tools
    assert "mcp__workflow__read_pull_request" in options.allowed_tools
    assert {"WebSearch", "WebFetch"} <= set(options.tools or [])


def test_plan_reviewer_changes_no_file() -> None:
    options = role_options(a_plan_reviewer(), Path("/review"), session_id=None)

    # TR-56: it reads its copy and the plan, and changes neither.
    assert not {"Edit", "Write", "NotebookEdit"} & set(options.tools or [])


def test_plan_reviewer_turn_cap_is_its_own_setting() -> None:
    # FR-6.
    assert (
        a_plan_reviewer().turn_cap == factory_config().settings.turn_caps.plan_reviewer
    )


def test_plan_reviewer_view_file_matches_the_code() -> None:
    saved = (VIEWS_FOLDER / "plan-reviewer.view.md").read_text(encoding="utf-8")

    # CS-6.
    assert saved == role_views()["plan-reviewer.view.md"]
