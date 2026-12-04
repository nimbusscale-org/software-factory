import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.loop.conftest import (
    ISSUE_BODY,
    ISSUE_NUMBER,
    MAKEFILE_WITH_TEST,
    RUN_BRANCH,
    doc_reviewer_turn,
    implementer_turn,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.plan_comment import PlanState, read_plan
from software_factory.loop.test_planning_loop import (
    CONCERN,
    NEEDS_TILES,
    declines,
    planner_turn,
    reviewer_turn,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

ACCEPTANCE_BRANCH = f"acceptance/issue-{ISSUE_NUMBER}"
PLANNERS_TEST = "tests/needs_tiles.sh"
OWNERS_TEST = "tests/owner.sh"


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    return author


def settling_roles() -> ScriptedQuery:
    return ScriptedQuery(
        [
            planner_turn({PLANNERS_TEST: NEEDS_TILES}, [PLANNERS_TEST]),
            reviewer_turn([CONCERN]),
            planner_turn({}, [PLANNERS_TEST], [declines("C1-1")]),
            reviewer_turn([], verdict="passed"),
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )


def unplanned_github() -> FakeGitHub:
    """A fake GitHub whose issue has no plan comment, so a run on it plans (FR-128)."""
    issue = FakeIssue(number=ISSUE_NUMBER, title="Add the tiles", body=ISSUE_BODY)
    return FakeGitHub(issues=[issue])


def file_on(remote: Path, branch: str, path: str) -> str:
    return run_git("show", f"{branch}:{path}", cwd=remote)


def test_plan_settled_in_planning_goes_on_to_a_pr(remote: Path, tmp_path: Path) -> None:
    github = unplanned_github()
    roles = settling_roles()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-149.
    assert (
        file_on(remote, ACCEPTANCE_BRANCH, PLANNERS_TEST).strip() == "test -f TILES.md"
    )
    # FR-150.
    plan = asyncio.run(read_plan(github, REPO, ISSUE_NUMBER))
    assert plan is not None
    assert plan.state == PlanState.SETTLED
    # FR-129: the run goes on to the implementation phase, and opens its PR.
    assert len(github.pull_requests) == 1
    [first_prompt, *_] = roles.prompts_of(IMPLEMENTER.name)
    assert "Write the tiles to TILES.md." in first_prompt
    # FR-67: the planner's test file is one of the run's acceptance test files.
    [first_commit, *_] = run_git(
        "rev-list", "--reverse", f"main..{RUN_BRANCH}", cwd=remote
    ).split()
    added = run_git("diff", "--name-only", "main", first_commit, cwd=remote)
    assert PLANNERS_TEST in added.split("\n")


def test_planners_tests_go_on_the_acceptance_branch_next_to_the_owners(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {OWNERS_TEST: "test -f TILES.md\n"})
    github = unplanned_github()

    start_run(services(github, settling_roles(), remote, tmp_path / "home"))

    # FR-149, FR-136: the owner's file stays as it is.
    assert file_on(remote, ACCEPTANCE_BRANCH, OWNERS_TEST) == "test -f TILES.md"
    assert (
        file_on(remote, ACCEPTANCE_BRANCH, PLANNERS_TEST).strip() == "test -f TILES.md"
    )
