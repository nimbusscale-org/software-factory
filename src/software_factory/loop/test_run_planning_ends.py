from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.github.fake_github import FakeGitHub, FakeIssue, FakeOption
from software_factory.loop.conftest import (
    ISSUE_BODY,
    ISSUE_NUMBER,
    MAKEFILE_WITH_TEST,
    RUN_BRANCH,
    board_status,
    doc_reviewer_turn,
    implementer_turn,
    issue_comments,
    push_files,
    quality_reviewer_turn,
    services,
    settled_plan_comment,
    start_run,
)
from software_factory.loop.run import RunEndedError
from software_factory.loop.test_planning_loop import planner_turn
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.plan_reviewer import PLAN_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

PARENT_NUMBER = 3


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    return author


def github_with_parent_in_backlog() -> FakeGitHub:
    github = FakeGitHub(
        issues=[
            FakeIssue(number=PARENT_NUMBER, title="Build the game", body="## Goal\n"),
            FakeIssue(
                number=ISSUE_NUMBER,
                title="Add the tiles",
                body=ISSUE_BODY,
                parent=PARENT_NUMBER,
            ),
        ]
    )
    backlog = FakeOption(id="opt-backlog", name="Backlog")
    github.board.options.append(backlog)
    github.board.items[github.issue(PARENT_NUMBER).id] = backlog.id
    return github


def test_run_on_a_settled_plan_moves_the_parent_issue(
    remote: Path, tmp_path: Path
) -> None:
    github = github_with_parent_in_backlog()
    github.comments[github.issue(ISSUE_NUMBER).id] = [settled_plan_comment()]
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-157: the parent moves whether or not the run plans.
    assert github.board.status_of(github.issue(PARENT_NUMBER)) == "In development"


def test_planners_job_that_aborts_ends_the_run(remote: Path, tmp_path: Path) -> None:
    github = github_with_parent_in_backlog()
    roles = ScriptedQuery(
        [
            planner_turn({"tests/tiles.sh": "exit 0\n"}, ["tests/tiles.sh"]),
            planner_turn({}, ["tests/tiles.sh"]),
        ]
    )

    with pytest.raises(RunEndedError, match=r"tests/tiles\.sh"):
        start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-139, FR-80: the planner's job aborts, so the plan reviewer never runs.
    assert roles.prompts_of(PLAN_REVIEWER) == []
    [comment] = issue_comments(github)
    # FR-14.
    assert "tests/tiles.sh" in comment
    # FR-13.
    assert board_status(github) == "Needs attention"
    # FR-34: a run that ends in planning pushes no run branch.
    assert run_git("branch", "--list", RUN_BRANCH, cwd=remote) == ""
