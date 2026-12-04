from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    MAKEFILE_WITH_TEST,
    RUN_BRANCH,
    board_status,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    issue_comments,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunRefusedError
from software_factory.roles.fake_agent_sdk import ScriptedQuery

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
    [comment] = issue_comments(github)
    assert reason in comment
    # FR-126: refused before any work, so the run pushes no run branch.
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
