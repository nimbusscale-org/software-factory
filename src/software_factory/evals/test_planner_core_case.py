"""Tests of the planner's core eval case, which load it, build its repo and do a role
run of it with a fake planner, without calling Claude."""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.evals.case import load_case
from software_factory.evals.eval_run import EvalServices, run_role_run
from software_factory.evals.repo import MAIN, pull_request_repo
from software_factory.evals.test_eval_run import FakeJudges
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.command import git
from software_factory.roles.fake_agent_sdk import (
    FakeQuery,
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.planner import PLANNER, PullRequestIssue, planner_message

if TYPE_CHECKING:
    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

CASE = Path(__file__).parents[3] / "evals" / "cases" / "planner-core"
BLUEPRINTS = "docs/blueprints/"
# One grader for each behavior the case checks: it settles what the docs settle,
# follows the docs over the merged PR, leaves names in the code and where code goes to
# the implementer, and changes only the blueprint and the specs.
BEHAVIORS = 4


def test_planners_core_case_loads_with_a_grader_for_each_behavior() -> None:
    case = load_case(CASE)

    # TD-50: a core eval case of the planner, with one grader for each behavior it
    # checks.
    assert case.tier == "core"
    assert case.role is not None
    assert case.role.role_name == "planner"
    assert len(case.role.graders) == BEHAVIORS
    # TD-61: the issue tool hands back the PR's issue, and the PR tool a merged PR,
    # whose approach the docs have since ruled out.
    assert case.role.issue_number is not None
    assert case.role.issue_body
    assert any(pr.state == "MERGED" for pr in case.role.pull_requests)


def test_planners_core_case_repo_is_a_pr_that_changes_one_draft_blueprint() -> None:
    case = load_case(CASE)
    assert case.role is not None

    async def changed_blueprints() -> list[str]:
        async with pull_request_repo(case) as repo:
            changed = await git(
                "diff", "--name-only", f"{MAIN}...{repo.head_branch}", cwd=repo.path
            )
        return [path for path in changed.split() if path.startswith(BLUEPRINTS)]

    # FR-406-2: the case's PR changes one blueprint, the one its role run gives the
    # planner.
    assert case.role.blueprint is not None
    assert asyncio.run(changed_blueprints()) == [case.role.blueprint]


def test_role_run_of_planners_core_case_starts_the_planner_on_its_draft(
    tmp_path: Path,
) -> None:
    case = load_case(CASE)
    role = case.role
    assert role is not None
    assert role.blueprint is not None
    assert role.issue_number is not None
    assert role.issue_body is not None
    blueprint = role.blueprint
    drafts: list[str] = []

    def play(cwd: Path) -> list[RawMessage]:
        drafts.append((cwd / blueprint).read_text(encoding="utf-8"))
        result: JsonValue = {
            "status": "finished",
            "reason": "",
            "questions": [],
            "blueprint": {"decisions": []},
            "answers": [],
        }
        return [result_message(structured_output=result)]

    roles = ScriptedQuery([RoleTurn(PLANNER, play)])
    judges = FakeJudges({grader.statement: ["pass"] * 3 for grader in role.graders})
    services = EvalServices(
        role_query=roles,
        judge_query=judges,
        session_query=FakeQuery([]),
        transcripts=tmp_path / "transcripts",
        role_users=FAKE_ROLE_USERS,
    )

    record = asyncio.run(run_role_run(case, role, 1, services))

    assert record.role_error is None
    [call] = roles.calls
    # TR-47: the planner starts on the case's draft blueprint, with the PR's issue, in
    # the planning loop's first message.
    issue = PullRequestIssue(number=role.issue_number, body=role.issue_body)
    assert call.prompt == planner_message(blueprint, issue)
    assert drafts
    assert drafts[0].strip()
