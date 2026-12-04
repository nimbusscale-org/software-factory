"""Tests of the planner's core eval case, which load it and build its repo without
calling Claude."""

import asyncio
from pathlib import Path

from software_factory.evals.case import load_case
from software_factory.evals.repo import built_repo

CASE = Path(__file__).parents[3] / "evals" / "cases" / "planner-core"


def test_planners_core_case_loads_with_a_grader_for_each_planted_problem() -> None:
    case = load_case(CASE)

    # TD-50.
    assert case.tier == "core"
    assert case.role is not None
    assert case.role.role_name == "planner"
    assert len(case.role.graders) == 6
    assert case.role.issue_body
    # TD-61: a merged PR whose approach the docs have since turned down.
    assert any(pr.state == "MERGED" for pr in case.role.pull_requests)


def test_planners_core_case_repo_holds_the_owners_acceptance_test() -> None:
    case = load_case(CASE)
    assert case.role is not None
    files = case.role.acceptance_test_files

    async def missing() -> list[str]:
        async with built_repo(case) as path:
            return [f for f in files if not (path / f).is_file()]

    # TR-47: the owner's test for one criterion, which the role gets as the acceptance
    # branch's file, is in the case's repo.
    assert files
    assert asyncio.run(missing()) == []
