"""Tests of loading and running an eval case of the planner or the plan reviewer."""

import asyncio
from typing import TYPE_CHECKING

import pytest
import yaml

from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.eval_run import run_role_run
from software_factory.evals.test_case import write_case
from software_factory.evals.test_planning_cases import (
    GRADER,
    OWNERS_TEST,
    PLACE_FILES,
    PLAN,
    PLANNERS_TEST,
    PULL_REQUEST,
    case_with,
    read_pull_request,
    services,
)
from software_factory.github.issue_details import IssueDetails
from software_factory.github.pull_request_details import PullRequestDetails
from software_factory.loop.test_planning_loop import (
    NEEDS_TILES,
    planner_turn,
    reviewer_turn,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.test_issue_tool import call_in
from software_factory.roles.workflow_tool import WORKFLOW_SERVER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

ISSUE: JsonValue = {
    "number": 12,
    "state": "CLOSED",
    "title": "Add the tiles",
    "body": "The tiles.",
    "comments": [],
    "parent": None,
    "sub_issues": [],
}
PLAN_FIELDS: dict[str, JsonValue] = {
    "approach": "Write the tiles to TILES.md, in the list's order.",
    "decisions": [],
    "test_files": [PLANNERS_TEST],
}
# A PR with a field `PullRequestDetails` doesn't have.
DRAFT_PULL_REQUEST: JsonValue = {
    "number": 9,
    "state": "OPEN",
    "title": "Deal the tiles at random",
    "body": "Deals each tile in a random order.",
    "comments": [],
    "draft": True,
}


@pytest.mark.parametrize(
    ("role", "error"),
    [
        (
            {"name": "plan-reviewer", "spec_diff": ""},
            r"has no plan for the role plan-reviewer",
        ),
        (
            {"name": "planner", "pull_requests": [PULL_REQUEST, PULL_REQUEST]},
            r"more than one PR with the number 9",
        ),
        (
            {"name": "planner", "pull_requests": [DRAFT_PULL_REQUEST]},
            r"isn't a valid case\.yaml:(.|\n)*pull_requests\.0\.draft",
        ),
    ],
    ids=["plan reviewer with no plan", "repeated PR number", "unknown PR field"],
)
def test_planning_case_whose_inputs_a_run_couldnt_give_fails_to_load(
    tmp_path: Path, role: JsonValue, error: str
) -> None:
    # TR-47: an eval case can't set an input a run couldn't give the role.
    with pytest.raises(EvalCaseError, match=error):
        case_with(tmp_path, role)


@pytest.mark.parametrize("name", ["planner", "plan-reviewer"])
def test_planning_case_with_no_issue_fails_to_load(tmp_path: Path, name: str) -> None:
    folder = write_case(
        tmp_path / "tiles",
        {
            "case.yaml": yaml.safe_dump(
                {
                    "name": "tiles",
                    "description": "D.",
                    "tier": "extended",
                    "tags": [],
                    "default": "role",
                    "role": {"name": name, "plan": PLAN}
                    if name == "plan-reviewer"
                    else {"name": name},
                }
            ),
            "place-files.sh": PLACE_FILES,
            "graders/role/01-docs.md": GRADER,
        },
    )

    # TR-47: a run always starts the planner and the plan reviewer with the issue.
    with pytest.raises(EvalCaseError, match=r"has no issue\.md"):
        load_case(folder)


def test_planner_case_whose_script_leaves_another_branch_checked_out_fails(
    tmp_path: Path,
) -> None:
    case = case_with(tmp_path, {"name": "planner", "runs": 1})
    (case.folder / "place-files.sh").write_text(
        PLACE_FILES + "git checkout -q -b tiles\n"
    )
    assert case.role is not None
    roles = ScriptedQuery([])

    # TR-47: the planner starts from the eval case's default branch, `main`.
    with pytest.raises(EvalCaseError, match="left tiles checked out"):
        asyncio.run(run_role_run(case, case.role, 1, services(roles, tmp_path)))
    assert roles.calls == []


@pytest.mark.parametrize(
    "role",
    [
        {"name": "planner", "runs": 1, "acceptance_test_files": ["tests/missing.sh"]},
        {
            "name": "plan-reviewer",
            "runs": 1,
            "plan": {**PLAN_FIELDS, "test_files": ["tests/missing.sh"]},
        },
    ],
    ids=["acceptance test file", "plan's test file"],
)
def test_planning_case_whose_file_isnt_on_main_fails_before_the_role_starts(
    tmp_path: Path, role: JsonValue
) -> None:
    case = case_with(tmp_path, role)
    assert case.role is not None
    roles = ScriptedQuery([])

    # TR-47: a role run doesn't start the role when `main` lacks a file the eval case
    # gives it.
    with pytest.raises(EvalCaseError, match=r"left no tests/missing\.sh on main"):
        asyncio.run(run_role_run(case, case.role, 1, services(roles, tmp_path)))
    assert roles.calls == []


def test_planning_case_whose_file_name_git_quotes_starts_the_role(
    tmp_path: Path,
) -> None:
    quoted = "tests/café.sh"
    case = case_with(
        tmp_path,
        {"name": "planner", "runs": 1, "acceptance_test_files": [quoted]},
    )
    (case.folder / "place-files.sh").write_text(
        PLACE_FILES + f"echo 'exit 1' > {quoted}\ngit add -A\ngit commit -q -m Cafe\n"
    )
    assert case.role is not None
    roles = ScriptedQuery([planner_turn({}, [])])

    record = asyncio.run(run_role_run(case, case.role, 1, services(roles, tmp_path)))

    # Bug: git quoted a non-ASCII path in its list of files on `main`, so a file that
    # was there counted as missing.
    assert record.role_error is None
    assert len(roles.calls) == 1


def test_planners_listed_test_file_it_didnt_write_has_no_text(tmp_path: Path) -> None:
    case = case_with(tmp_path, {"name": "planner", "runs": 1})
    assert case.role is not None
    missing = "tests/never_written.sh"
    roles = ScriptedQuery(
        [
            planner_turn(
                {PLANNERS_TEST: NEEDS_TILES}, [PLANNERS_TEST, missing, "../outside.sh"]
            )
        ]
    )

    record = asyncio.run(run_role_run(case, case.role, 1, services(roles, tmp_path)))

    # TD-42: the judges see the planner's result with each file the plan lists, and
    # None for each one the planner didn't write.
    assert record.role_error is None
    result = record.role_result
    assert isinstance(result, dict)
    assert result["test_files"] == {
        PLANNERS_TEST: NEEDS_TILES,
        missing: None,
        "../outside.sh": None,
    }
    assert result["spec_diff"] == ""


def test_plan_reviewers_tools_answer_from_its_cases_issues_and_prs(
    tmp_path: Path,
) -> None:
    case = case_with(
        tmp_path,
        {
            "name": "plan-reviewer",
            "runs": 1,
            "acceptance_test_files": [OWNERS_TEST],
            "plan": PLAN,
            "issues": [ISSUE],
            "pull_requests": [PULL_REQUEST],
        },
    )
    assert case.role is not None
    roles = ScriptedQuery([reviewer_turn([])])

    record = asyncio.run(run_role_run(case, case.role, 1, services(roles, tmp_path)))

    assert record.role_error is None
    [call] = roles.calls
    servers = call.options.mcp_servers
    assert isinstance(servers, dict)
    server = servers[WORKFLOW_SERVER]
    # TD-61.
    issue = asyncio.run(call_in(server, 12))
    assert IssueDetails.model_validate_json(issue.text).state == "CLOSED"
    pull_request = asyncio.run(read_pull_request(server, 9))
    assert PullRequestDetails.model_validate_json(pull_request).state == "MERGED"
    # TR-53, TD-62: the plan reviewer's web tools are left out.
    assert {"WebSearch", "WebFetch"} <= set(call.options.disallowed_tools)
