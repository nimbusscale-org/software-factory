from typing import TYPE_CHECKING

import pytest

from software_factory.git import working_copy
from software_factory.github.pull_request import PullRequest
from software_factory.loop.conftest import (
    board_status,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import WorkingCopyLeftError
from software_factory.role_users import RoleCommandError
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.role_users import RoleUser


def test_working_copy_that_isnt_removed_keeps_the_runs_pr(
    remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail_removal(_user: RoleUser, _path: Path) -> None:
        reason = "rm: Permission denied"
        raise RoleCommandError(reason)

    monkeypatch.setattr(working_copy, "remove_as", fail_removal)
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    with pytest.raises(WorkingCopyLeftError) as left:
        start_run(services(github, roles, remote, tmp_path / "home"), rounds=1)

    # Bug: a working copy that couldn't be removed made a run that opened its PR say
    # the run didn't start.
    [opened] = github.pull_requests
    assert isinstance(left.value.outcome, PullRequest)
    assert left.value.outcome.number == opened.number
    assert "Permission denied" in str(left.value)
    assert board_status(github) == "In review"
