from pathlib import Path

from software_factory.config import factory_config
from software_factory.roles.definition import OPUS, RoleDefinition, role_options
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.planner import (
    PLANNER,
    PlannerResult,
    PullRequestIssue,
    planner,
    planner_message,
)
from software_factory.roles.views import VIEWS_FOLDER, role_views

BLUEPRINT = "docs/blueprints/tile-cache.md"


def a_planner() -> RoleDefinition[PlannerResult]:
    return planner(fake_issue_tool(()), fake_pull_request_tool(()))


def test_planner_is_a_role_on_opus_that_hands_back_its_result() -> None:
    definition = a_planner()

    # AD-8.
    assert definition.model == OPUS
    # TR-1: the workflow checks the planner's result against its own schema.
    assert definition.name == PLANNER
    assert definition.result_model is PlannerResult


def test_planner_reads_the_projects_issues_and_prs_and_the_web() -> None:
    options = role_options(a_planner(), Path("/plan"), session_id=None)

    # TR-406-1, TD-406-2.
    assert "mcp__workflow__read_issue" in options.allowed_tools
    assert "mcp__workflow__read_pull_request" in options.allowed_tools
    assert {"WebSearch", "WebFetch"} <= set(options.tools or [])


def test_planner_changes_nothing_on_github() -> None:
    options = role_options(a_planner(), Path("/plan"), session_id=None)

    # TR-406-1: it reads the project's issues and PRs without changing them.
    assert options.env["GH_TOKEN"] == options.env["GITHUB_TOKEN"] == ""
    # TD-732-1.
    assert {"Bash(git push:*)", "Bash(git commit:*)"} <= set(options.disallowed_tools)


def test_planner_keeps_its_prompt_cache_for_an_hour() -> None:
    options = role_options(a_planner(), Path("/plan"), session_id=None)

    # TD-410-1, TD-406-3: the workflow resumes the planner for each answer it gives.
    assert options.env["CLAUDE_CODE_PROMPT_CACHE_TTL"] == "1h"


def test_planner_turn_budget_is_its_own_setting() -> None:
    # FR-528-2.
    assert a_planner().turn_budget == factory_config().settings.turn_budgets.planner


def test_planner_first_message_gives_the_issue_and_the_blueprint() -> None:
    issue = PullRequestIssue(
        number=4417, body="Cache each map tile the board draws, so it loads once."
    )

    message = planner_message(BLUEPRINT, issue)

    # TR-406-1: the number and body of the issue the PR closes or is part of.
    assert "4417" in message
    assert "Cache each map tile the board draws, so it loads once." in message
    # FR-406-1: the blueprint the PR changes, which it finishes.
    assert BLUEPRINT in message


def test_planner_first_message_with_no_issue_still_gives_the_blueprint() -> None:
    message = planner_message(BLUEPRINT, None)

    # FR-406-1, TD-406-5: with no issue, the planner still gets the blueprint.
    assert BLUEPRINT in message


def test_planner_view_file_matches_the_code() -> None:
    saved = (VIEWS_FOLDER / "planner.view.md").read_text(encoding="utf-8")

    # CS-6.
    assert saved == role_views()["planner.view.md"]
