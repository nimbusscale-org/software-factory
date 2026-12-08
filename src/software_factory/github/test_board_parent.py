import asyncio

import pytest

from software_factory.config import factory_config
from software_factory.github.board import move_parent_issue
from software_factory.github.fake_board import FakeBoard, FakeOption
from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.github.issue import read_issue

PARENT = FakeIssue(number=3, title="Build the game", body="## Goal\n")
TILES = FakeIssue(number=7, title="Add the tiles", body="## Why\n", parent=3)


def put_on_board(board: FakeBoard, issue: FakeIssue, status: str) -> None:
    option = next((o for o in board.options if o.name == status), None)
    if option is None:
        option = FakeOption(id=f"opt-{status}", name=status)
        board.options.append(option)
    board.items[issue.id] = option.id


def move_parent(github: FakeGitHub) -> None:
    async def moved() -> None:
        issue = await read_issue(github, REPO, TILES.number)
        await move_parent_issue(github, REPO, issue)

    asyncio.run(moved())


@pytest.mark.parametrize("status", ["Backlog", "Ready"])
def test_parent_in_backlog_or_ready_moves_to_in_development(status: str) -> None:
    github = FakeGitHub(issues=[PARENT, TILES])
    put_on_board(github.board, PARENT, status)

    move_parent(github)

    # FR-157.
    assert github.board.status_of(PARENT) == "In development"


@pytest.mark.parametrize("status", ["In review", "Done", "Needs attention"])
def test_parent_in_a_later_status_stays_there(status: str) -> None:
    github = FakeGitHub(issues=[PARENT, TILES])
    put_on_board(github.board, PARENT, status)

    move_parent(github)

    # FR-157: a status past Ready is the owner's to set.
    assert github.board.status_of(PARENT) == status


def test_parent_not_on_the_board_stays_off_it() -> None:
    github = FakeGitHub(issues=[PARENT, TILES])

    move_parent(github)

    # FR-157.
    assert PARENT.id not in github.board.items


def test_parent_in_ready_on_another_board_stays_off_the_factorys_board() -> None:
    other = FakeBoard(number=factory_config().board.number + 1, id="PVT_other")
    put_on_board(other, PARENT, "Ready")
    github = FakeGitHub(issues=[PARENT, TILES], boards=[other, FakeBoard()])

    move_parent(github)

    # FR-157: only the status on the board the factory's config names counts.
    assert other.status_of(PARENT) == "Ready"
    assert PARENT.id not in github.board.items
