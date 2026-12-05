"""Tests of a role run of the planner and of the plan reviewer."""

import asyncio
from typing import TYPE_CHECKING

import pytest
import yaml
from mcp.client import Client
from mcp.types import TextContent

from software_factory.config import factory_config
from software_factory.conftest import run_git
from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.eval_run import EvalServices, role_model, run_role_run
from software_factory.evals.repo import place_files
from software_factory.evals.test_case import write_case
from software_factory.evals.test_eval_run import FakeJudges
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.github.issue_details import IssueDetails
from software_factory.github.pull_request_details import PullRequestDetails
from software_factory.loop.conftest import SeenReviewCopies
from software_factory.loop.plan_messages import first_review_message
from software_factory.roles.fake_agent_sdk import (
    FakeQuery,
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import PLAN_REVIEWER, plan_reviewer
from software_factory.roles.planner import (
    PLANNER,
    PullRequestIssue,
    planner,
    planner_message,
)
from software_factory.roles.pull_request_tool import PULL_REQUEST_TOOL
from software_factory.roles.workflow_tool import WORKFLOW_SERVER

if TYPE_CHECKING:
    from pathlib import Path

    from claude_agent_sdk import McpServerConfig
    from pydantic import JsonValue

    from software_factory.evals.case import EvalCase
    from software_factory.evals.summary import RoleRunRecord
    from software_factory.roles.fake_agent_sdk import RawMessage

HEAD_BRANCH = "blueprint-tile-cache"
BLUEPRINT = "docs/blueprints/tile-cache.md"
SPEC = "docs/functional-spec.md"
DRAFT_LINE = "Cache each map tile. How long a tile stays is open."
FINISHED_LINE = "A tile stays in the cache for a day."
SPEC_LINE = "**FR-1.** The map shall load each tile once a day."
# On `main` only, merged after the PR's head branch branched off it.
LATER_LINE = "Merged after the blueprint branch began."
DRAFT = f"# The tile cache\n\n{DRAFT_LINE}\n"
FINISHED = f"{DRAFT}\n{FINISHED_LINE}\n"
ISSUE_NUMBER = 12
ISSUE_BODY = "## Why\n\nCache each map tile the board draws, so it loads once.\n"
# `main` holds the docs, and a later commit. The PR's head branch, checked out, holds
# the draft blueprint.
PLACE_FILES = f"""\
set -eu
git init -q -b main
mkdir -p docs/blueprints
echo '# Functional spec' > {SPEC}
git add -A
git commit -q -m 'Add the docs'
git checkout -q -b {HEAD_BRANCH}
printf '%s' '{DRAFT}' > {BLUEPRINT}
git add -A
git commit -q -m 'Draft the tile cache'
git checkout -q main
echo '{LATER_LINE}' > docs/later.md
git add -A
git commit -q -m 'Add a later doc'
git checkout -q {HEAD_BRANCH}
"""
# For the plan reviewer: the planner's changes, left in the head branch's working
# tree, not committed, with a new file.
PLANNERS_CHANGES = f"""\
printf '%s' '{FINISHED}' > {BLUEPRINT}
echo '{SPEC_LINE}' >> {SPEC}
echo '# Tiles' > docs/tiles.md
"""
ISSUE: JsonValue = {
    "number": 30,
    "state": "CLOSED",
    "title": "Keep the map's tiles",
    "body": "The owner's decision: a day.",
    "comments": [],
    "parent": None,
    "sub_issues": [],
}
PULL_REQUEST: JsonValue = {
    "number": 9,
    "state": "MERGED",
    "title": "Keep each tile in a cache file",
    "body": "Writes each tile to tiles.cache.",
    "comments": [],
}
HOW_LONG: JsonValue = {
    "about": DRAFT_LINE,
    "unclear": "How long a tile stays in the cache.",
    "decision": "A day, as the owner decided in issue #30.",
}
PROBLEM = "The blueprint adds an export command the issue doesn't ask for."
GRADER = "---\ntype: llm\n---\n\nThe result settles how long a tile stays.\n"


def planning_case(
    tmp_path: Path,
    role: dict[str, JsonValue],
    *,
    issue: bool = True,
    planners_changes: bool = False,
) -> Path:
    """The folder of an eval case of the planner or the plan reviewer, whose `role`
    section is `role`."""
    files = {
        "case.yaml": yaml.safe_dump(
            {
                "name": "tile-cache",
                "description": "D.",
                "tier": "extended",
                "tags": [],
                "default": "role",
                "role": role,
            }
        ),
        "place-files.sh": PLACE_FILES + (PLANNERS_CHANGES if planners_changes else ""),
        "graders/role/01-settles.md": GRADER,
    }
    if issue:
        files["issue.md"] = ISSUE_BODY
    return write_case(tmp_path / "cases" / "tile-cache", files)


def run_case(
    case: EvalCase, roles: ScriptedQuery, judges: FakeJudges, tmp_path: Path
) -> RoleRunRecord:
    assert case.role is not None
    services = EvalServices(
        role_query=roles,
        judge_query=judges,
        session_query=FakeQuery([]),
        transcripts=tmp_path / "transcripts",
        role_users=FAKE_ROLE_USERS,
    )
    return asyncio.run(run_role_run(case, case.role, 1, services))


def planner_turn(seen: list[str]) -> RoleTurn:
    """The planner keeps the blueprint as its copy holds it in `seen`, finishes it,
    adds an item to the spec, and hands back the blueprint as finished."""

    def play(cwd: Path) -> list[RawMessage]:
        seen.append((cwd / BLUEPRINT).read_text(encoding="utf-8"))
        (cwd / BLUEPRINT).write_text(FINISHED, encoding="utf-8")
        with (cwd / SPEC).open("a", encoding="utf-8") as spec:
            spec.write(f"{SPEC_LINE}\n")
        result: JsonValue = {
            "status": "finished",
            "reason": "",
            "questions": [],
            "blueprint": {"decisions": [HOW_LONG]},
            "answers": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(PLANNER, play)


def reviewer_turn(seen: SeenReviewCopies) -> RoleTurn:
    """The plan reviewer keeps a copy of its copy in `seen`, and hands back one
    finding."""

    def play(cwd: Path) -> list[RawMessage]:
        seen.keep(cwd, "plan-review")
        result: JsonValue = {
            "status": "done",
            "reason": "",
            "findings": [
                {
                    "problem": PROBLEM,
                    "reasons": "The issue asks only for the cache.",
                    "suggested_approach": None,
                    "mark": "important",
                }
            ],
            "verdict": None,
            "to_owner_reason": None,
        }
        return [result_message(structured_output=result)]

    return RoleTurn(PLAN_REVIEWER, play)


async def call_tool(server: McpServerConfig, tool: str, number: int) -> str:
    """Calls a tool the workflow defines on `server`, as the role's Claude Code
    does."""
    if server["type"] != "sdk":
        message = "The tools the workflow defines run in its own process."
        raise ValueError(message)
    async with Client(server["instance"]) as client:
        result = await client.call_tool(tool, {"number": number})
    return "".join(c.text for c in result.content if isinstance(c, TextContent))


def review_diff(case: EvalCase, tmp_path: Path) -> str:
    """The PR's changes since its head branch branched off `main`, with the planner's
    changes, from a repo the eval case's script builds."""
    repo = tmp_path / "expected"
    repo.mkdir()
    asyncio.run(place_files(case, repo))
    run_git("add", "--all", cwd=repo)
    start = run_git("merge-base", "main", "HEAD", cwd=repo)
    return run_git(
        *("diff", "--cached", "--no-color", "--no-ext-diff", "--no-textconv", start),
        cwd=repo,
    )


def test_role_run_of_the_planner_starts_it_as_the_planning_loop_does(
    tmp_path: Path,
) -> None:
    folder = planning_case(
        tmp_path,
        {
            "name": "planner",
            "runs": 1,
            "blueprint": BLUEPRINT,
            "issue_number": ISSUE_NUMBER,
            "issues": [ISSUE],
            "pull_requests": [PULL_REQUEST],
        },
    )
    case = load_case(folder)
    seen: list[str] = []
    roles = ScriptedQuery([planner_turn(seen)])
    judges = FakeJudges({"settles": ["pass"] * 3})

    record = run_case(case, roles, judges, tmp_path)

    assert record.role_error is None
    [call] = roles.calls
    definition = planner(fake_issue_tool(()), fake_pull_request_tool(()))
    # TR-38.
    assert call.role == PLANNER
    assert case.role is not None
    assert role_model(case.role) == definition.model
    assert (call.options.model, call.options.effort) == (
        definition.model,
        definition.effort,
    )
    assert call.options.max_turns == factory_config().settings.turn_caps.planner
    # TR-53, TD-62.
    assert {"WebSearch", "WebFetch"} <= set(call.options.disallowed_tools)
    # TR-47: the blueprint's path and the PR's issue, in the loop's first message.
    issue = PullRequestIssue(number=ISSUE_NUMBER, body=ISSUE_BODY)
    assert call.prompt == planner_message(BLUEPRINT, issue)
    # TR-47: the planner's copy is the PR's head branch.
    assert seen == [DRAFT]
    servers = call.options.mcp_servers
    assert isinstance(servers, dict)
    server = servers[WORKFLOW_SERVER]
    # TD-61: the issue tool and the PR tool answer from the eval case's files.
    answer = asyncio.run(call_tool(server, "read_issue", 30))
    assert (
        IssueDetails.model_validate_json(answer).body == "The owner's decision: a day."
    )
    answer = asyncio.run(call_tool(server, PULL_REQUEST_TOOL, 9))
    assert PullRequestDetails.model_validate_json(answer).state == "MERGED"
    # TR-38: the result is the planner's first result.
    result = record.role_result
    assert isinstance(result, dict)
    assert result["status"] == "finished"
    assert result["blueprint"] == {"decisions": [HOW_LONG]}
    # TD-423-1: the judges see the planner's changes in its copy, and the summary
    # keeps them.
    assert record.role_diff is not None
    assert FINISHED_LINE in record.role_diff
    assert SPEC_LINE in record.role_diff
    assert judges.prompts
    for prompt in judges.prompts:
        assert FINISHED_LINE in prompt
        assert SPEC_LINE in prompt


def test_role_run_of_the_planner_with_no_issue_starts_it_as_for_a_pr_naming_none(
    tmp_path: Path,
) -> None:
    folder = planning_case(
        tmp_path, {"name": "planner", "runs": 1, "blueprint": BLUEPRINT}, issue=False
    )
    roles = ScriptedQuery([planner_turn([])])
    judges = FakeJudges({"settles": ["pass"] * 3})

    record = run_case(load_case(folder), roles, judges, tmp_path)

    assert record.role_error is None
    [call] = roles.calls
    # TR-47, TD-406-5: the planner gets no issue when the PR names none.
    assert call.prompt == planner_message(BLUEPRINT, None)


def test_role_run_of_the_plan_reviewer_starts_its_first_review_as_the_loop_does(
    tmp_path: Path,
) -> None:
    folder = planning_case(
        tmp_path,
        {
            "name": "plan-reviewer",
            "runs": 1,
            "blueprint": BLUEPRINT,
            "issue_number": ISSUE_NUMBER,
            "issues": [ISSUE],
            "pull_requests": [PULL_REQUEST],
        },
        planners_changes=True,
    )
    case = load_case(folder)
    seen = SeenReviewCopies(tmp_path / "seen")
    roles = ScriptedQuery([reviewer_turn(seen)])
    judges = FakeJudges({"settles": ["pass"] * 3})

    record = run_case(case, roles, judges, tmp_path)

    assert record.role_error is None
    [call] = roles.calls
    definition = plan_reviewer(fake_issue_tool(()), fake_pull_request_tool(()))
    # TR-38.
    assert call.role == PLAN_REVIEWER
    assert case.role is not None
    assert role_model(case.role) == definition.model
    assert (call.options.model, call.options.effort) == (
        definition.model,
        definition.effort,
    )
    assert call.options.max_turns == factory_config().settings.turn_caps.plan_reviewer
    # TR-53, TD-62.
    assert {"WebSearch", "WebFetch"} <= set(call.options.disallowed_tools)
    # TR-47: the issue, the blueprint's path and the PR's changes since its head
    # branch branched off `main`, with the planner's changes, in the loop's message.
    issue = PullRequestIssue(number=ISSUE_NUMBER, body=ISSUE_BODY)
    diff = review_diff(case, tmp_path)
    assert call.prompt == first_review_message(issue, BLUEPRINT, diff)
    assert LATER_LINE not in call.prompt
    # TR-47: its copy is the head branch with the planner's changes, not committed.
    [copy] = seen.copies
    assert (copy / BLUEPRINT).read_text(encoding="utf-8") == FINISHED
    assert (copy / "docs" / "tiles.md").is_file()
    assert run_git("show", f"HEAD:{BLUEPRINT}", cwd=copy) == DRAFT.strip()
    servers = call.options.mcp_servers
    assert isinstance(servers, dict)
    # TD-61.
    answer = asyncio.run(call_tool(servers[WORKFLOW_SERVER], PULL_REQUEST_TOOL, 9))
    assert PullRequestDetails.model_validate_json(answer).state == "MERGED"
    # TR-38: the result is the plan reviewer's first review.
    result = record.role_result
    assert isinstance(result, dict)
    findings = result["findings"]
    assert isinstance(findings, list)
    [finding] = findings
    assert isinstance(finding, dict)
    assert finding["problem"] == PROBLEM
    assert result["verdict"] is None


PLANNING_ROLE: dict[str, JsonValue] = {
    "runs": 1,
    "blueprint": BLUEPRINT,
    "issue_number": ISSUE_NUMBER,
}


@pytest.mark.parametrize(
    ("name", "key", "value"),
    [
        ("planner", "acceptance_test_files", ["tests/test_tiles.py"]),
        ("planner", "findings_to_check", []),
        ("planner", "findings_to_validate", []),
        ("plan-reviewer", "acceptance_test_files", ["tests/test_tiles.py"]),
        ("plan-reviewer", "findings_to_check", []),
        ("quality-reviewer", "pull_requests", [PULL_REQUEST]),
        ("quality-reviewer", "blueprint", BLUEPRINT),
        ("doc-reviewer", "issue_number", ISSUE_NUMBER),
        ("fact-checker", "pull_requests", [PULL_REQUEST]),
    ],
)
def test_input_the_role_isnt_given_is_refused(
    tmp_path: Path, name: str, key: str, value: JsonValue
) -> None:
    base = PLANNING_ROLE if name in ("planner", "plan-reviewer") else {"runs": 1}
    folder = planning_case(tmp_path, {**base, "name": name, key: value})

    # TR-47.
    with pytest.raises(EvalCaseError, match=f"{key} for the role {name}"):
        load_case(folder)


@pytest.mark.parametrize("name", ["planner", "plan-reviewer"])
def test_planning_case_with_no_blueprint_is_refused(tmp_path: Path, name: str) -> None:
    folder = planning_case(
        tmp_path, {"name": name, "runs": 1, "issue_number": ISSUE_NUMBER}
    )

    # TR-47: the planning loop always starts the role on the PR's blueprint.
    with pytest.raises(EvalCaseError, match="blueprint"):
        load_case(folder)


@pytest.mark.parametrize("name", ["planner", "plan-reviewer"])
def test_planning_case_with_an_issue_and_no_issue_number_is_refused(
    tmp_path: Path, name: str
) -> None:
    folder = planning_case(tmp_path, {"name": name, "runs": 1, "blueprint": BLUEPRINT})

    # TR-47: the planning loop gives the role the issue's number with its body.
    with pytest.raises(EvalCaseError, match="issue_number"):
        load_case(folder)
