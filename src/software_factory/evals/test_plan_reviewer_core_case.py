"""Tests of the plan reviewer's core eval case, which load it and build its repo
without calling Claude."""

import asyncio
from pathlib import Path

from software_factory.evals.case import load_case
from software_factory.evals.repo import built_repo

CASE = Path(__file__).parents[3] / "evals" / "cases" / "plan-reviewer-core"


def test_plan_reviewers_core_case_loads_with_a_grader_for_each_planted_problem() -> (
    None
):
    case = load_case(CASE)

    # TD-50.
    assert case.tier == "core"
    assert case.role is not None
    assert case.role.role_name == "plan-reviewer"
    assert len(case.role.graders) == 6
    assert case.role.issue_body
    assert case.role.plan is not None


def test_plan_reviewers_core_case_repo_holds_the_plans_and_the_owners_tests() -> None:
    case = load_case(CASE)
    assert case.role is not None
    assert case.role.plan is not None
    files = [*case.role.acceptance_test_files, *case.role.plan.test_files]

    async def missing() -> list[str]:
        async with built_repo(case) as path:
            return [f for f in files if not (path / f).is_file()]

    # TR-47: the owner's test on the acceptance branch, and the planner's tests.
    assert case.role.acceptance_test_files
    assert case.role.plan.test_files
    assert asyncio.run(missing()) == []
