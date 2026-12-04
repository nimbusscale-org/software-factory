import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.github.fake_github import REPO
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    MAKEFILE_WITH_TEST,
    RUN_BRANCH,
    board_status,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.plan_comment import plan_comment, read_plan
from software_factory.loop.run import RunRefusedError
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.planner import Plan

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    return author


def test_acceptance_test_that_passes_on_the_default_branch_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(
        author,
        {
            "tests/passes.sh": "exit 0\n",
            "tests/needs_tiles.sh": "test -f TILES.md\n",
        },
    )
    github = fake_github()

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    reason = str(refused.value)
    # FR-126, FR-122: the reason names each file that passed, and only those.
    assert "tests/passes.sh" in reason
    assert "needs_tiles" not in reason
    # FR-123.
    assert board_status(github) == "Needs attention"
    # FR-124.
    [comment] = github.comments[github.issue(ISSUE_NUMBER).id]
    assert reason in comment
    # FR-126: refused before any work, so the run pushes no run branch.
    assert run_git("branch", "--list", RUN_BRANCH, cwd=remote) == ""


def test_unsettled_plan_refuses_the_run(remote: Path, tmp_path: Path) -> None:
    github = fake_github()
    issue_id = github.issue(ISSUE_NUMBER).id
    github.comments[issue_id] = [
        plan_comment(
            plan=Plan(approach="Draw the tiles.", decisions=[], test_files=[]),
            spec_diff="",
            declined=[],
            unsettled_reason="Only the owner can choose the tiles' file format.",
        )
    ]
    plan = asyncio.run(read_plan(github, REPO, ISSUE_NUMBER))
    assert plan is not None

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    reason = str(refused.value)
    # FR-127, FR-122: the reason links the plan comment.
    assert plan.url in reason
    # FR-123.
    assert board_status(github) == "Needs attention"
    # FR-124.
    assert reason in github.comments[issue_id][-1]
    assert run_git("branch", "--list", RUN_BRANCH, cwd=remote) == ""


def test_pr_comment_lists_no_acceptance_tests_that_passed_before_the_work(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {"tests/needs_tiles.sh": "test -f TILES.md\n"})
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-126: no run gets past admission with a file that passed, so the comment on
    # the PR (FR-89) has no list of them.
    assert "passed before the implementer started" not in comment
