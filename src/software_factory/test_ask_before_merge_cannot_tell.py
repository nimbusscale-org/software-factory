from typing import TYPE_CHECKING

import pytest

from software_factory.test_ask_before_merge import (
    REPO,
    FakeGitHub,
    asked,
    before,
    run_hook,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def github(tmp_path: Path) -> FakeGitHub:
    return FakeGitHub(tmp_path)


@pytest.mark.parametrize("call", ["pr view", "files", "settings"])
def test_asks_when_a_call_to_github_fails(github: FakeGitHub, call: str) -> None:
    github.add_pr(4812, ["src/app.py"])
    github.failing = [call]

    printed = before(github, "gh pr merge 4812")

    # FR-664-3.
    asked(printed)


@pytest.mark.parametrize(
    "settings",
    ["[protected_files\npaths = [", '[protected_files]\npaths = "ruff.toml"\n'],
)
def test_asks_when_it_cannot_read_the_protected_files(
    github: FakeGitHub, settings: str
) -> None:
    github.add_pr(4812, ["ruff.toml"])
    github.settings[REPO] = settings

    printed = before(github, "gh pr merge 4812")

    # FR-664-3.
    asked(printed)


def test_asks_when_github_does_not_list_every_file(github: FakeGitHub) -> None:
    pull_request = github.add_pr(4812, [f"src/{n}.py" for n in range(3000)])
    pull_request["changedFiles"] = 3001

    printed = before(github, "gh pr merge 4812")

    # FR-664-3.
    asked(printed)


@pytest.mark.parametrize("stdin", ["", "not JSON", "{}"])
def test_asks_when_it_cannot_read_the_tool_call(github: FakeGitHub, stdin: str) -> None:
    printed = run_hook(github, stdin)

    # FR-664-3.
    asked(printed)
