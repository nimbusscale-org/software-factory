"""Tests of the board when a comment the run posts fails."""

from typing import TYPE_CHECKING

import pytest

from software_factory.github.pull_request import OpenedPullRequestError
from software_factory.loop.conftest import (
    board_status,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("mark", "status"), [("nit", "In review"), ("to_check", "Needs attention")]
)
def test_failed_pr_comment_still_moves_the_issue(
    remote: Path, tmp_path: Path, mark: str, status: str
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([finding(mark, "A name could be clearer.")]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()
    github.broken.add("AddComment")

    with pytest.raises(OpenedPullRequestError):
        start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-603-2, FR-29.
    assert board_status(github) == status


def test_failed_issue_comment_as_the_run_ends_still_moves_the_issue(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery([implementer_turn({}, "Nothing")])
    github = fake_github()
    github.broken.add("AddComment")

    with pytest.raises(RunEndedError) as ended:
        start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-13.
    assert board_status(github) == "Needs attention"
    # FR-161.
    message = str(ended.value)
    assert "The comment on the issue couldn't be posted: " in message
    assert "couldn't be moved" not in message
