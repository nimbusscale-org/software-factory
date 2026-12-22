"""Tests of the init script's Lefthook warning on less common shapes of the config."""

from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.repo_init.conftest import init
from software_factory.repo_init.fake_init_github import FakeInitGitHub
from software_factory.repo_init.lefthook import LEFTHOOK_FILE

if TYPE_CHECKING:
    from pathlib import Path

SKIP_IN_A_GROUP = """\
pre-commit:
  jobs:
    - run: make format
    - group:
        jobs:
          - run: make check
            skip:
              - ref: acceptance/*
"""
SKIP_ON_A_SCRIPT = """\
pre-commit:
  scripts:
    check.sh:
      runner: bash
      skip:
        - ref: acceptance/*
"""
A_HOOK_THAT_HOLDS_ITSELF = """\
pre-commit: &hook
  commands:
    check: *hook
"""


def warnings_for(remote: Path, author: Path, config: bytes) -> list[str]:
    (author / LEFTHOOK_FILE).write_bytes(config)
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", "Add Lefthook", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)
    result = init(FakeInitGitHub(), remote, check=True)
    return [warning for warning in result.warnings if LEFTHOOK_FILE in warning]


@pytest.mark.parametrize(
    "config",
    [
        pytest.param(SKIP_IN_A_GROUP, id="a skip on a job in a group"),
        pytest.param(SKIP_ON_A_SCRIPT, id="a skip on a script"),
        pytest.param("pre-commit:\npre-push: {}\n", id="hooks that run nothing"),
        pytest.param("# No hooks.\n", id="an empty config"),
    ],
)
def test_a_config_that_cant_refuse_acceptance_tests_gets_no_warning(
    remote: Path, author: Path, config: str
) -> None:
    # FR-690-1.
    assert warnings_for(remote, author, config.encode()) == []


def test_a_hook_in_a_config_that_isnt_utf_8_is_warned_about(
    remote: Path, author: Path
) -> None:
    config = b"# Pr\xfcfung\npre-commit:\n  jobs:\n    - run: make check\n"

    # FR-690-1.
    [warning] = warnings_for(remote, author, config)
    assert "pre-commit hook doesn't skip" in warning


@pytest.mark.parametrize(
    "config",
    [
        pytest.param("- pre-commit\n", id="a list"),
        pytest.param("note: 2026-02-30\n", id="a date that doesn't exist"),
        pytest.param(A_HOOK_THAT_HOLDS_ITSELF, id="a hook that holds itself"),
    ],
)
def test_a_config_the_init_script_cant_read_is_warned_about(
    remote: Path, author: Path, config: str
) -> None:
    # FR-690-4.
    [warning] = warnings_for(remote, author, config.encode())
    assert "can't tell whether" in warning
    assert "pre-commit and pre-push" in warning
