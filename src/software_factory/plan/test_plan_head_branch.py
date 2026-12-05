from typing import TYPE_CHECKING

import pytest

from software_factory.plan.plan import PlanEndedError
from software_factory.plan.test_plan import (
    BLUEPRINT,
    DRAFT,
    QUESTION,
    open_pull_request,
    planner_result,
    planner_turn,
    start_plan,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path


def test_pr_whose_head_branch_isnt_in_the_repo_says_so(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    [pull_request] = github.pull_requests
    pull_request.head = "branch-in-a-fork"
    roles = ScriptedQuery([planner_turn(planner_result("questions", [QUESTION]))])

    # Bug: a PR from a fork, whose head branch isn't in the repo, ended with git's
    # error about a ref that doesn't exist.
    with pytest.raises(PlanEndedError, match="head branch, branch-in-a-fork, isn't"):
        start_plan(github, roles, remote, tmp_path / "home")
