"""Tests of a role run of the plan reviewer."""

import asyncio
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.conftest import run_git
from software_factory.evals.case import load_case
from software_factory.evals.eval_run import role_model
from software_factory.evals.repo import place_files
from software_factory.evals.test_eval_run import FakeJudges
from software_factory.evals.test_planning_role_runs import (
    BLUEPRINT,
    DRAFT,
    FINISHED,
    ISSUE,
    ISSUE_BODY,
    ISSUE_NUMBER,
    LATER_LINE,
    PULL_REQUEST,
    call_tool,
    planning_case,
    run_case,
)
from software_factory.git.command import git
from software_factory.github.pull_request_details import PullRequestDetails
from software_factory.loop.conftest import SeenReviewCopies
from software_factory.loop.plan_messages import first_review_message
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import PLAN_REVIEWER, plan_reviewer
from software_factory.roles.planner import PullRequestIssue
from software_factory.roles.pull_request_tool import PULL_REQUEST_TOOL
from software_factory.roles.workflow_tool import WORKFLOW_SERVER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.evals.case import EvalCase
    from software_factory.roles.fake_agent_sdk import RawMessage

PROBLEM = "The blueprint adds an export command the issue doesn't ask for."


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


def review_diff(case: EvalCase, tmp_path: Path) -> str:
    """The PR's changes since its head branch branched off `main`, with the planner's
    changes, from a repo the eval case's script builds."""
    repo = tmp_path / "expected"
    repo.mkdir()
    asyncio.run(place_files(case, repo))
    run_git("add", "--all", cwd=repo)
    start = run_git("merge-base", "main", "HEAD", cwd=repo).strip()
    return asyncio.run(
        git(
            *("diff", "--cached", "--no-color", "--no-ext-diff", "--no-textconv"),
            start,
            cwd=repo,
        )
    )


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
    assert run_git("show", f"HEAD:{BLUEPRINT}", cwd=copy) == DRAFT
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
