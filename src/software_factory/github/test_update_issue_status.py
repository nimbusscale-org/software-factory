import asyncio

import pytest

from software_factory.github.api import GitHubError
from software_factory.github.fake_board import FakeBoard, FakeOption
from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.github.update_issue_status import update_issue_status

TILES = FakeIssue(number=7, title="Add the tiles", body="## Why\n\nTiles.\n")


def test_a_status_the_board_lacks_changes_nothing_and_lists_the_boards() -> None:
    board = FakeBoard(
        options=[FakeOption("opt-0", "Todo"), FakeOption("opt-1", "Done")]
    )
    github = FakeGitHub(issues=[TILES], boards=[board])

    with pytest.raises(GitHubError) as error:
        asyncio.run(update_issue_status(github, REPO, TILES.number, "ready"))

    # FR-689-5: the factory's config has the status, and the board doesn't.
    assert github.mutations == []
    assert "Todo, Done" in str(error.value)
