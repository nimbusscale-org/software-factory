"""Tests of the `factory` label a run adds to its issue."""

from typing import TYPE_CHECKING

import pytest

from software_factory.loop.admission import RunRefusedError
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_settings,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path


def test_run_that_opens_its_pr_labels_its_issue(remote: Path, tmp_path: Path) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-429-1.
    assert github.issue(ISSUE_NUMBER).labels == ["factory"]


def test_run_that_ends_without_a_pr_still_labels_its_issue(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery([implementer_turn({}, "Nothing")])
    github = fake_github()

    with pytest.raises(RunEndedError):
        start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-429-1.
    assert github.issue(ISSUE_NUMBER).labels == ["factory"]


def test_refused_run_doesnt_label_its_issue(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_settings(author, "turn_cap = 2\n")
    github = fake_github()

    with pytest.raises(RunRefusedError):
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    # FR-429-1: the label goes on only once the admission phase lets the run start.
    assert github.issue(ISSUE_NUMBER).labels == []
