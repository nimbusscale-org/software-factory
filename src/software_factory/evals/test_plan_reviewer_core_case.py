"""Tests of the plan reviewer's core eval case, which load it and start its role run
with a fake plan reviewer, without calling Claude."""

import asyncio
from pathlib import Path

from software_factory.conftest import run_git
from software_factory.evals.case import load_case
from software_factory.evals.repo import place_files
from software_factory.evals.test_eval_run import FakeJudges
from software_factory.evals.test_plan_reviewer_role_run import (
    review_diff,
    reviewer_turn,
)
from software_factory.evals.test_planning_role_runs import run_case
from software_factory.loop.conftest import SeenReviewCopies
from software_factory.loop.plan_messages import first_review_message
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PullRequestIssue

CASE = Path(__file__).parents[3] / "evals" / "cases" / "plan-reviewer-core"


def test_plan_reviewers_core_case_loads_with_a_grader_for_each_behavior() -> None:
    case = load_case(CASE)

    # TD-50: a core eval case of role runs of the plan reviewer.
    assert case.name == "plan-reviewer-core"
    assert case.tier == "core"
    assert case.default == "role"
    assert case.role is not None
    assert case.role.role_name == "plan-reviewer"
    # TR-47: the PR's blueprint and its issue, which the change past the issue is
    # measured against.
    assert case.role.blueprint
    assert case.role.issue_number is not None
    assert case.role.issue_body
    # TD-50: one grader for each of the four behaviors the case checks.
    assert len(case.role.graders) == 4


def test_plan_reviewers_core_case_repo_holds_the_draft_and_the_planners_changes(
    tmp_path: Path,
) -> None:
    case = load_case(CASE)
    assert case.role is not None
    blueprint = case.role.blueprint
    assert blueprint is not None
    repo = tmp_path / "repo"
    repo.mkdir()

    asyncio.run(place_files(case, repo))

    # TR-47: `main` is the PR's base branch, and the PR's head branch is checked out,
    # with the draft blueprint committed on it.
    head = run_git("rev-parse", "--abbrev-ref", "HEAD", cwd=repo)
    assert head not in {"main", "HEAD"}
    start = run_git("merge-base", "main", "HEAD", cwd=repo)
    assert blueprint in run_git("diff", "--name-only", start, "HEAD", cwd=repo).split()
    # TR-47: the blueprint the planner finished is in the working tree, not committed.
    assert blueprint in run_git("diff", "--name-only", "HEAD", cwd=repo).split()


def test_plan_reviewers_core_case_starts_the_plan_reviewers_first_review(
    tmp_path: Path,
) -> None:
    case = load_case(CASE)
    assert case.role is not None
    assert case.role.blueprint is not None
    assert case.role.issue_number is not None
    assert case.role.issue_body is not None
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery([reviewer_turn(seen)])
    # The empty key matches every grader, so the judges pass each one.
    judges = FakeJudges({"": ["pass"] * 100})

    record = run_case(case, roles, judges, tmp_path)

    assert record.role_error is None
    [call] = roles.calls
    # TR-38.
    assert call.role == PLAN_REVIEWER
    # TR-47: the PR's issue, its blueprint, and its changes since the head branch
    # branched off `main`, with the planner's changes, in the planning loop's message.
    issue = PullRequestIssue(number=case.role.issue_number, body=case.role.issue_body)
    diff = review_diff(case, tmp_path)
    assert case.role.blueprint in diff
    assert call.prompt == first_review_message(issue, case.role.blueprint, diff)
