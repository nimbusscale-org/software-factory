import sys

import pytest

from software_factory.github import status_command as command
from software_factory.github.fake_board import FakeBoard, FakeOption
from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue

TILES = FakeIssue(number=7, title="Add the tiles", body="## Why\n\nTiles.\n")


def test_a_status_missing_from_the_board_itself_changes_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    board = FakeBoard(
        options=[FakeOption("opt-0", "Todo"), FakeOption("opt-1", "Done")]
    )
    github = FakeGitHub(issues=[TILES], boards=[board])
    monkeypatch.setattr(command, "gh_graphql", github)
    arguments = ["update-issue-status", str(REPO), str(TILES.number), "ready"]
    monkeypatch.setattr(sys, "argv", arguments)

    with pytest.raises(SystemExit) as error:
        command.main()

    # FR-689-5.
    assert github.mutations == []
    assert "no status 'Ready'" in str(error.value.code)
    assert "'Todo', 'Done'" in str(error.value.code)
