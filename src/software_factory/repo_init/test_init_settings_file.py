"""Tests of the factory settings file that the init script adds to a project's repo."""

import tomllib
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.loop.settings import project_settings
from software_factory.repo_init.conftest import (
    INIT_BRANCH,
    file_on,
    init,
    merge_the_pr,
)
from software_factory.repo_init.fake_init_github import FakeInitGitHub

if TYPE_CHECKING:
    from pathlib import Path

SETTINGS = "software-factory.toml"
PROTECTED = {
    "Makefile",
    ".github/workflows/checks.yml",
    ".claude/settings.json",
    SETTINGS,
}


def test_init_adds_a_settings_file_that_protects_the_check_files(
    remote: Path,
) -> None:
    init(FakeInitGitHub(), remote)

    added = file_on(remote, INIT_BRANCH, SETTINGS)
    # FR-690-2.
    assert added is not None
    paths = project_settings(added).protected_files.paths
    assert sorted(paths) == sorted(PROTECTED)
    # FR-690-2: the file sets nothing else, so each other setting keeps its default.
    assert set(tomllib.loads(added)) == {"protected_files"}


def test_init_tells_the_owner_to_protect_the_projects_other_check_files(
    remote: Path,
) -> None:
    github = FakeInitGitHub()

    check = init(github, remote, check=True)
    result = init(github, remote)

    # FR-690-3.
    [line] = [x for x in result.lines if SETTINGS in x]
    assert "linter" in line
    [pull_request] = github.pull_requests
    assert line in pull_request.body
    # FR-57.
    assert line in check.lines


@pytest.mark.parametrize(
    "own",
    [
        pytest.param('[protected_files]\npaths = ["lint/"]\n', id="its own list"),
        pytest.param("[turn_budgets]\nimplementer = 40\n", id="no list"),
        pytest.param("", id="an empty file"),
    ],
)
def test_init_leaves_a_settings_file_thats_there_as_it_is(
    remote: Path, author: Path, own: str
) -> None:
    github = FakeInitGitHub()
    init(github, remote)
    merge_the_pr(github, author)
    # Once the checks workflow is on main, a second run sets up the merge queue.
    init(github, remote)
    added = file_on(remote, "main", SETTINGS)
    commit_file(author, SETTINGS, own)
    run_git("push", "--quiet", "origin", "main", cwd=author)

    again = init(github, remote)

    # FR-690-2.
    assert added is not None
    # FR-56.
    assert again.lines == []
    assert again.pull_request is None
    assert file_on(remote, "main", SETTINGS) == own
