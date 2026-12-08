from typing import TYPE_CHECKING

import pytest

from software_factory.github.fake_board import FakeOption
from software_factory.github.fake_github import FakeGitHub, FakeIssue
from software_factory.loop.conftest import (
    ISSUE_BODY,
    ISSUE_NUMBER,
    MAKEFILE_WITH_TEST,
    doc_reviewer_turn,
    implementer_turn,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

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


def test_run_on_a_sub_issue_moves_the_parent_issue(
    remote: Path, tmp_path: Path
) -> None:
    github = github_with_parent_in_backlog()
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-157.
    assert github.board.status_of(github.issue(PARENT_NUMBER)) == "In development"
