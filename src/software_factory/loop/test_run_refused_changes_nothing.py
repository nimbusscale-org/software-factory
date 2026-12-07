"""Tests that a refused run makes no change on GitHub."""

from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.github.fake_github import FakeGitHub, FakeIssue
from software_factory.loop.admission import RunRefusedError
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    MAKEFILE_WITH_TEST,
    fake_github,
    push_acceptance_branch,
    push_files,
    push_settings,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


def issue_without_its_sections(_: Path) -> FakeGitHub:
    issue = FakeIssue(number=ISSUE_NUMBER, title="Add the tiles", body="Add tiles.\n")
    return FakeGitHub(issues=[issue])


def setting_that_isnt_valid(author: Path) -> FakeGitHub:
    push_settings(author, "turn_cap = 2\n")
    return fake_github()


def acceptance_test_that_already_passes(author: Path) -> FakeGitHub:
    # The last check of the admission phase, after the project's targets have run.
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_acceptance_branch(author, {"tests/passes.sh": "exit 0\n"})
    return fake_github()


def every_ref(remote: Path) -> str:
    return run_git("for-each-ref", "--format=%(refname) %(objectname)", cwd=remote)


@pytest.mark.parametrize(
    "refusal",
    [
        issue_without_its_sections,
        setting_that_isnt_valid,
        acceptance_test_that_already_passes,
    ],
)
def test_refused_run_makes_no_change_on_github(
    remote: Path,
    author: Path,
    tmp_path: Path,
    refusal: Callable[[Path], FakeGitHub],
) -> None:
    github = refusal(author)
    refs_before = every_ref(remote)

    with pytest.raises(RunRefusedError):
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    # FR-514-1.
    assert github.mutations == []
    assert every_ref(remote) == refs_before
