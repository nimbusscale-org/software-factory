from pathlib import Path

from software_factory.config import factory_config
from software_factory.roles.definition import OPUS, RoleDefinition, role_options
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.planner import PLANNER, PlannerResult, planner
from software_factory.roles.views import VIEWS_FOLDER, role_views

OWNERS_TEST = "tests/test_owner.py"


def a_planner() -> RoleDefinition[PlannerResult]:
    return planner(fake_issue_tool(()), fake_pull_request_tool(()), (OWNERS_TEST,))


def test_planner_is_a_role_on_opus_that_hands_back_a_plan() -> None:
    definition = a_planner()

    # AD-8.
    assert definition.model == OPUS
    # FR-134, FR-144: it hands back questions or a plan, and its answers to a review.
    assert definition.name == PLANNER
    assert definition.result_model is PlannerResult


def test_planner_reads_the_projects_issues_and_prs_and_the_web() -> None:
    options = role_options(a_planner(), Path("/plan"), session_id=None)

    # TR-55, TD-66.
    assert "mcp__workflow__read_issue" in options.allowed_tools
    assert "mcp__workflow__read_pull_request" in options.allowed_tools
    assert {"WebSearch", "WebFetch"} <= set(options.tools or [])


def test_planner_changes_nothing_on_github() -> None:
    options = role_options(a_planner(), Path("/plan"), session_id=None)

    # TR-55: it reads the project's issues and PRs without changing them (AD-7).
    assert {"Bash(gh:*)", "Bash(git push:*)", "Bash(git commit:*)"} <= set(
        options.disallowed_tools
    )


def test_planner_leaves_the_owners_acceptance_test_files_as_they_are() -> None:
    # FR-136: the edit guard refuses its edits to the acceptance branch's files.
    assert a_planner().acceptance_test_files == (OWNERS_TEST,)


def test_planner_turn_cap_is_its_own_setting() -> None:
    # FR-6.
    assert a_planner().turn_cap == factory_config().settings.turn_caps.planner


def test_planner_view_file_matches_the_code() -> None:
    saved = (VIEWS_FOLDER / "planner.view.md").read_text(encoding="utf-8")

    # CS-6.
    assert saved == role_views()["planner.view.md"]
