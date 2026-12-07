"""Tests of the admission phase's checks of the run's issue against the issue rules."""

from typing import TYPE_CHECKING

import pytest

from software_factory.github.fake_github import FakeGitHub, FakeIssue
from software_factory.loop.admission import RunRefusedError
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    doc_reviewer_turn,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

TASK_BODY = (
    "## Why\n\nThe game needs tiles.\n\n"
    "## Design\n\nNone.\n\n"
    "## Do\n\n1. Add the tiles.\n\n"
    "## Acceptance criteria\n\n- The game has tiles.\n"
)
BUG_BODY = (
    "## What happened\n\nThe game dealt no tiles.\n\n"
    "## Expected\n\nThe game deals 7 tiles to each player.\n\n"
    "## Design\n\nNone.\n\n"
    "## Do\n\n1. Deal the tiles.\n\n"
    "## Acceptance criteria\n\n- The game deals 7 tiles to each player.\n"
)
QUESTION_BODY = (
    "## Question\n\nHow many tiles does each player get?\n\n"
    "## Context\n\nThe rules don't say.\n\n"
    "## Options\n\nNone yet.\n"
)


def refused_reason(github: FakeGitHub, remote: Path, home: Path) -> str:
    roles = ScriptedQuery([])
    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, roles, remote, home))
    # Refused before any work.
    assert not roles.prompts_of(IMPLEMENTER.name)
    assert github.pull_requests == []
    return str(refused.value)


def test_issue_that_isnt_a_task_or_a_bug_refuses_the_run(
    remote: Path, tmp_path: Path
) -> None:
    issue = FakeIssue(
        number=ISSUE_NUMBER,
        title="How many tiles?",
        body=QUESTION_BODY,
        issue_type="Question",
    )
    github = FakeGitHub(issues=[issue])

    reason = refused_reason(github, remote, tmp_path / "home")

    # FR-428-2: the reason names the issue's type.
    assert "Question" in reason


def test_issue_with_a_sub_issue_refuses_the_run(remote: Path, tmp_path: Path) -> None:
    issue = FakeIssue(number=ISSUE_NUMBER, title="Add the tiles", body=TASK_BODY)
    sub_issue = FakeIssue(
        number=8, title="Add the blank tiles", body=TASK_BODY, parent=ISSUE_NUMBER
    )
    github = FakeGitHub(issues=[issue, sub_issue])

    reason = refused_reason(github, remote, tmp_path / "home")

    # FR-428-3.
    assert "sub-issue" in reason


def test_task_issue_that_lacks_sections_refuses_the_run(
    remote: Path, tmp_path: Path
) -> None:
    body = "## Why\n\nThe game needs tiles.\n\n## Acceptance criteria\n\n- Tiles.\n"
    issue = FakeIssue(number=ISSUE_NUMBER, title="Add the tiles", body=body)
    github = FakeGitHub(issues=[issue])

    reason = refused_reason(github, remote, tmp_path / "home")

    # FR-428-4: the reason names each section the body lacks, and no other.
    assert "## Design" in reason
    assert "## Do" in reason
    assert "## Why" not in reason
    assert "## Acceptance criteria" not in reason


def test_bug_issue_that_lacks_sections_refuses_the_run(
    remote: Path, tmp_path: Path
) -> None:
    # A task issue's body, which lacks the sections a bug issue's body has in place
    # of Why.
    issue = FakeIssue(
        number=ISSUE_NUMBER, title="Deal the tiles", body=TASK_BODY, issue_type="Bug"
    )
    github = FakeGitHub(issues=[issue])

    reason = refused_reason(github, remote, tmp_path / "home")

    # FR-428-4: the reason names each section the bug issue's body lacks.
    assert "## What happened" in reason
    assert "## Expected" in reason
    assert "## Design" not in reason


def test_bug_issue_with_each_section_isnt_refused(remote: Path, tmp_path: Path) -> None:
    issue = FakeIssue(
        number=ISSUE_NUMBER, title="Deal the tiles", body=BUG_BODY, issue_type="Bug"
    )
    github = FakeGitHub(issues=[issue])
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Deal the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    pull_request = start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-428-2, FR-428-4: a bug issue with each of its sections runs.
    assert pull_request.number == github.pull_requests[0].number
