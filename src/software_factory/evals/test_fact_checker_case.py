"""Tests of the fact checker's eval case, and of a role run of the fact checker."""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from software_factory.evals.case import load_case
from software_factory.evals.eval_run import EvalServices, run_role_run
from software_factory.evals.test_case import write_case
from software_factory.evals.test_eval_run import ISSUE_BODY, PLACE_FILES, FakeJudges
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.github.issue_details import IssueDetails
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    FakeQuery,
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.test_issue_tool import call_in
from software_factory.roles.workflow_tool import WORKFLOW_SERVER

if TYPE_CHECKING:
    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

CASES = Path(__file__).parents[3] / "evals" / "cases"
WHAT_TO_CHECK = "Read issue #12, and see whether it's closed."
ISSUE: JsonValue = {
    "number": 12,
    "state": "CLOSED",
    "title": "Add the tiles",
    "body": "The tiles.",
    "comments": [],
    "parent": None,
    "sub_issues": [],
}
FINDING_TO_CHECK: JsonValue = {
    "id": "R1-1",
    "reviewer": "doc-reviewer",
    "file": "docs/blueprints/tiles.md",
    "line": 3,
    "label": "V1",
    "mark": "to_check",
    "problem": "The blueprint is retired, but issue #12 may still be open.",
    "what_to_check": WHAT_TO_CHECK,
}
DROPS = "The fact checker drops R1-1, since issue #12 is closed."


def test_fact_checkers_eval_case_loads_and_is_core() -> None:
    case = load_case(CASES / "fact-check-outcomes")

    # The issue's acceptance criteria: the eval case loads, and is core.
    assert case.tier == "core"
    assert case.default == "role"
    assert case.role is not None
    assert case.role.role_name == "fact-checker"


def fact_checker_turn() -> RoleTurn:
    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each finding.",
            "settled": [
                {
                    "finding_id": "R1-1",
                    "label": "D1",
                    "label_reason": "Issue #12 is closed, so the claim is false.",
                    "mark": "dropped",
                    "evidence": "The issue tool read #12, whose state is CLOSED.",
                }
            ],
            "still_open": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FACT_CHECKER, turn)


def test_role_run_of_the_fact_checker_gets_its_cases_findings_and_issues(
    tmp_path: Path,
) -> None:
    role: JsonValue = {
        "name": "fact-checker",
        "runs": 1,
        "findings_to_check": [FINDING_TO_CHECK],
        "issues": [ISSUE],
    }
    folder = write_case(
        tmp_path / "cases" / "retired-blueprint",
        {
            "case.yaml": yaml.safe_dump(
                {
                    "name": "retired-blueprint",
                    "description": "D.",
                    "tier": "extended",
                    "tags": [],
                    "default": "role",
                    "role": role,
                }
            ),
            "place-files.sh": PLACE_FILES,
            "issue.md": ISSUE_BODY,
            "graders/role/01-drops.md": f"---\ntype: llm\n---\n\n{DROPS}\n",
        },
    )
    case = load_case(folder)
    assert case.role is not None
    roles = ScriptedQuery([fact_checker_turn()])
    services = EvalServices(
        role_query=roles,
        judge_query=FakeJudges({"drops": ["pass"] * 3}),
        session_query=FakeQuery([]),
        transcripts=tmp_path / "transcripts",
        role_users=FAKE_ROLE_USERS,
    )

    record = asyncio.run(run_role_run(case, case.role, 1, services))

    assert record.role_error is None
    [call] = roles.calls
    # TR-38.
    assert call.role == FACT_CHECKER
    # TR-47: the findings to check and the issue's body its eval case sets.
    assert "R1-1" in call.prompt
    assert WHAT_TO_CHECK in call.prompt
    assert "The cart needs a total." in call.prompt
    # TR-53, TD-62.
    assert {"WebSearch", "WebFetch"} <= set(call.options.disallowed_tools)
    servers = call.options.mcp_servers
    assert isinstance(servers, dict)
    server = servers[WORKFLOW_SERVER]
    # TD-61: the issue tool answers from the eval case's issues.
    answer = asyncio.run(call_in(server, 12))
    assert IssueDetails.model_validate_json(answer.text).state == "CLOSED"
    missing = asyncio.run(call_in(server, 13))
    assert missing.text == "The project's repo has no issue #13."
