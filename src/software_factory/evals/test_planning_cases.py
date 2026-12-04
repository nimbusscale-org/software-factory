"""Tests of a role run of the planner and of the plan reviewer."""

import asyncio
from typing import TYPE_CHECKING

import pytest
import yaml
from mcp.client import Client
from mcp.types import TextContent

from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.eval_run import EvalServices, run_role_run
from software_factory.evals.test_case import write_case
from software_factory.evals.test_eval_run import ISSUE_BODY, FakeJudges
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.github.pull_request_details import PullRequestDetails
from software_factory.loop.plan_messages import first_review_message, planner_message
from software_factory.loop.test_planning_loop import (
    NEEDS_TILES,
    SPEC_EDIT,
    planner_turn,
    reviewer_turn,
)
from software_factory.roles.fake_agent_sdk import FakeQuery, ScriptedQuery
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PLANNER, Plan
from software_factory.roles.pull_request_tool import PULL_REQUEST_TOOL
from software_factory.roles.workflow_tool import WORKFLOW_SERVER

if TYPE_CHECKING:
    from pathlib import Path

    from claude_agent_sdk import McpServerConfig
    from pydantic import JsonValue

    from software_factory.evals.case import EvalCase

OWNERS_TEST = "tests/owner.sh"
PLANNERS_TEST = "tests/needs_tiles.sh"
PLACE_FILES = f"""\
set -eu
git init -q -b main
printf 'setup:\\n\\t@true\\n\\ntest:\\n\\t@sh "$(FILE)"\\n' > Makefile
mkdir -p docs tests
echo '# Functional spec' > docs/functional-spec.md
echo 'test -f TILES.md' > {OWNERS_TEST}
echo 'test -f TILES.md' > {PLANNERS_TEST}
git add -A
git commit -q -m 'Add the game'
"""
PULL_REQUEST: JsonValue = {
    "number": 9,
    "state": "MERGED",
    "title": "Deal the tiles at random",
    "body": "Deals each tile in a random order.",
    "comments": [],
}
PLAN: JsonValue = {
    "approach": "Write the tiles to TILES.md, in the list's order.",
    "decisions": [],
    "test_files": [PLANNERS_TEST],
}
SPEC_DIFF = "--- a/docs/functional-spec.md\n+++ b/docs/functional-spec.md\n"
GRADER = "---\ntype: llm\n---\n\nThe plan follows the docs.\n"


def case_with(tmp_path: Path, role: JsonValue) -> EvalCase:
    folder = write_case(
        tmp_path / "cases" / "tiles",
        {
            "case.yaml": yaml.safe_dump(
                {
                    "name": "tiles",
                    "description": "D.",
                    "tier": "extended",
                    "tags": [],
                    "default": "role",
                    "role": role,
                }
            ),
            "place-files.sh": PLACE_FILES,
            "issue.md": ISSUE_BODY,
            "graders/role/01-docs.md": GRADER,
        },
    )
    return load_case(folder)


def services(roles: ScriptedQuery, tmp_path: Path) -> EvalServices:
    return EvalServices(
        role_query=roles,
        judge_query=FakeJudges({"docs": ["pass"] * 3}),
        session_query=FakeQuery([]),
        transcripts=tmp_path / "transcripts",
        role_users=FAKE_ROLE_USERS,
    )


async def read_pull_request(server: McpServerConfig, number: int) -> str:
    if server["type"] != "sdk":
        message = "The tools the workflow defines run in its own process."
        raise ValueError(message)
    async with Client(server["instance"]) as client:
        result = await client.call_tool(PULL_REQUEST_TOOL, {"number": number})
    return "".join(c.text for c in result.content if isinstance(c, TextContent))


def test_role_run_of_the_planner_gets_its_cases_issue_tests_and_prs(
    tmp_path: Path,
) -> None:
    case = case_with(
        tmp_path,
        {
            "name": "planner",
            "runs": 1,
            "acceptance_test_files": [OWNERS_TEST],
            "issues": [],
            "pull_requests": [PULL_REQUEST],
        },
    )
    assert case.role is not None
    roles = ScriptedQuery(
        [
            planner_turn(
                {PLANNERS_TEST: NEEDS_TILES, "docs/functional-spec.md": SPEC_EDIT},
                [PLANNERS_TEST],
            )
        ]
    )

    record = asyncio.run(run_role_run(case, case.role, 1, services(roles, tmp_path)))

    assert record.role_error is None
    [call] = roles.calls
    # TR-38.
    assert call.role == PLANNER
    # TR-47: the issue's body and the acceptance test files, as the loop gives them.
    assert call.prompt == planner_message(ISSUE_BODY, [OWNERS_TEST])
    servers = call.options.mcp_servers
    assert isinstance(servers, dict)
    # TD-61: the PR tool answers from the eval case's PRs.
    answer = asyncio.run(read_pull_request(servers[WORKFLOW_SERVER], 9))
    assert PullRequestDetails.model_validate_json(answer).state == "MERGED"
    # TR-38: the graders see the plan, the planner's test files and its spec edits.
    result = record.role_result
    assert isinstance(result, dict)
    assert result["test_files"] == {PLANNERS_TEST: NEEDS_TILES}
    assert "+**FR-1.** The game shall draw each tile." in str(result["spec_diff"])
    assert "Write the tiles to TILES.md." in str(result["result"])


def test_role_run_of_the_plan_reviewer_gets_its_cases_plan(tmp_path: Path) -> None:
    case = case_with(
        tmp_path,
        {
            "name": "plan-reviewer",
            "runs": 1,
            "acceptance_test_files": [OWNERS_TEST],
            "plan": PLAN,
            "spec_diff": SPEC_DIFF,
            "issues": [],
            "pull_requests": [PULL_REQUEST],
        },
    )
    assert case.role is not None
    concern = "No test checks an empty tile list."
    roles = ScriptedQuery([reviewer_turn([concern])])

    record = asyncio.run(run_role_run(case, case.role, 1, services(roles, tmp_path)))

    assert record.role_error is None
    [call] = roles.calls
    # TR-38.
    assert call.role == PLAN_REVIEWER
    # TR-47: the message that starts its first review, as the loop gives it.
    plan = Plan.model_validate(PLAN)
    files = [OWNERS_TEST, PLANNERS_TEST]
    assert call.prompt == first_review_message(ISSUE_BODY, files, plan, SPEC_DIFF)
    # TR-38.
    assert concern in str(record.role_result)


@pytest.mark.parametrize(
    ("name", "key", "value"),
    [
        ("planner", "findings_to_check", []),
        ("planner", "plan", PLAN),
        ("plan-reviewer", "earlier_findings", []),
        ("fact-checker", "pull_requests", []),
        ("quality-reviewer", "plan", PLAN),
    ],
)
def test_input_a_run_doesnt_give_the_role_is_refused(
    tmp_path: Path, name: str, key: str, value: JsonValue
) -> None:
    # TR-47.
    with pytest.raises(
        EvalCaseError,
        match=f"{key} for the role {name}, and a run doesn't give that role that input",
    ):
        case_with(tmp_path, {"name": name, "runs": 1, key: value})
