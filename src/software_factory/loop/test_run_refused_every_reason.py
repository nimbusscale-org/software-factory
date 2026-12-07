"""Tests that a refused run gives the reason from each admission check that ran."""

from typing import TYPE_CHECKING

import pytest

from software_factory.github.fake_github import FakeGitHub, FakeIssue
from software_factory.loop.admission import RunRefusedError
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    push_files,
    push_settings,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

# A spec that defines FR-1 twice, which the doc check prints as a RULE line.
BROKEN_SPEC = (
    "# Functional spec\n\n## F-SEC-1. Tiles\n\n"
    "**FR-1.** The game shall deal 7 tiles to each player.\n\n"
    "**FR-1.** The game shall deal 8 tiles to each player.\n"
)
BROKEN_RULE = "RULE docs/functional-spec.md:7 FR-1 is defined twice in this doc"
BAD_SETTING = "turn_budgets.implementer: Input should be greater than or equal to 1"
# A body with a Why and nothing else.
SHORT_BODY = "## Why\n\nThe game needs tiles.\n"


def question_with_a_sub_issue() -> FakeGitHub:
    issue = FakeIssue(
        number=ISSUE_NUMBER,
        title="Add the tiles",
        body=SHORT_BODY,
        issue_type="Question",
    )
    sub_issue = FakeIssue(
        number=8, title="Add the blank tiles", body=SHORT_BODY, parent=ISSUE_NUMBER
    )
    return FakeGitHub(issues=[issue, sub_issue])


def test_refused_run_gives_the_reason_from_each_check(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_settings(author, "[turn_budgets]\nimplementer = 0\n")
    push_files(author, {"docs/functional-spec.md": BROKEN_SPEC})
    github = FakeGitHub(
        issues=[
            FakeIssue(number=ISSUE_NUMBER, title="Add the tiles", body=SHORT_BODY),
            FakeIssue(
                number=8,
                title="Add the blank tiles",
                body=SHORT_BODY,
                parent=ISSUE_NUMBER,
            ),
        ]
    )

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    reason = str(refused.value)
    # FR-428-1: the setting check, the doc check and each issue check give a reason.
    assert BAD_SETTING in reason
    assert BROKEN_RULE in reason
    assert "sub-issue" in reason
    assert "## Design" in reason


def test_issue_checks_give_their_reasons_when_the_clone_fails(tmp_path: Path) -> None:
    github = question_with_a_sub_issue()
    missing = tmp_path / "missing.git"

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, ScriptedQuery([]), missing, tmp_path / "home"))

    reason = str(refused.value)
    # FR-428-1: the checks of the issue don't depend on the clone.
    assert "git clone" in reason
    assert "Question" in reason
    assert "sub-issue" in reason
