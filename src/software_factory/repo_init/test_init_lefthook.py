"""Tests of the init script's warning about a Lefthook hook that can refuse an issue's
acceptance tests."""

from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.repo_init import command
from software_factory.repo_init.conftest import (
    INIT_BRANCH,
    file_on,
    init,
    merge_the_pr,
    use_github_for_the_check_command,
)
from software_factory.repo_init.fake_init_github import REPO_NAME, FakeInitGitHub

if TYPE_CHECKING:
    from pathlib import Path

LEFTHOOK = "lefthook.yml"

NO_SKIP = """\
pre-commit:
  commands:
    check:
      run: make check
"""
OTHER_SKIPS = """\
pre-commit:
  skip:
    - merge
    - ref: main
  commands:
    check:
      skip: false
      run: make check
"""
SKIP_ON_ANOTHER_HOOK = """\
commit-msg:
  skip:
    - ref: acceptance/*
  commands:
    message:
      run: ./check-message
pre-commit:
  jobs:
    - run: make check
"""

SKIP_ON_THE_HOOK = """\
pre-commit:
  skip:
    - merge
    - ref: acceptance/*
  commands:
    check:
      run: make check
"""
TRUE_ON_THE_HOOK = """\
pre-commit:
  skip: true
  commands:
    check:
      run: make check
"""
SKIP_ON_ONE_COMMAND = """\
pre-commit:
  commands:
    format:
      run: make format
    check:
      skip:
        - ref: acceptance/*
      run: make check
"""
TRUE_ON_ONE_COMMAND = """\
pre-commit:
  commands:
    format:
      run: make format
    check:
      skip: true
      run: make check
"""
SKIP_ON_ONE_JOB = """\
pre-commit:
  jobs:
    - run: make format
    - run: make check
      skip:
        - ref: acceptance/*
"""
ONLY_ANOTHER_HOOK = """\
commit-msg:
  commands:
    message:
      run: ./check-message
"""


def push_lefthook(author: Path, text: str, branch: str = "main") -> None:
    commit_file(author, LEFTHOOK, text)
    run_git("push", "--quiet", "origin", branch, cwd=author)


def lefthook_warnings(warnings: list[str]) -> list[str]:
    return [x for x in warnings if LEFTHOOK in x]


@pytest.mark.parametrize(
    "config",
    [
        pytest.param(NO_SKIP, id="no skip"),
        pytest.param(OTHER_SKIPS, id="skips for other cases"),
        pytest.param(SKIP_ON_ANOTHER_HOOK, id="a skip on another hook"),
    ],
)
@pytest.mark.parametrize("hook", ["pre-commit", "pre-push"])
def test_a_hook_that_doesnt_skip_acceptance_branches_is_warned_about(
    remote: Path, author: Path, hook: str, config: str
) -> None:
    push_lefthook(author, config.replace("pre-commit", hook))
    github = FakeInitGitHub()

    check = init(github, remote, check=True)
    result = init(github, remote)

    # FR-690-1.
    [warning] = lefthook_warnings(result.warnings)
    assert hook in warning
    assert "acceptance/*" in warning
    assert "acceptance tests" in warning
    assert lefthook_warnings(check.warnings) == [warning]


def test_each_hook_that_doesnt_skip_acceptance_branches_gets_its_own_warning(
    remote: Path, author: Path
) -> None:
    push_lefthook(author, NO_SKIP + NO_SKIP.replace("pre-commit", "pre-push"))

    both = init(FakeInitGitHub(), remote, check=True)
    push_lefthook(author, SKIP_ON_THE_HOOK + NO_SKIP.replace("pre-commit", "pre-push"))
    one = init(FakeInitGitHub(), remote, check=True)

    # FR-690-1.
    warnings = lefthook_warnings(both.warnings)
    assert len(warnings) == 2
    assert any("pre-commit" in x for x in warnings)
    assert any("pre-push" in x for x in warnings)
    [warning] = lefthook_warnings(one.warnings)
    assert "pre-push" in warning


@pytest.mark.parametrize(
    "fixed",
    [
        pytest.param(SKIP_ON_THE_HOOK, id="a skip on the hook"),
        pytest.param(TRUE_ON_THE_HOOK, id="skip true on the hook"),
        pytest.param(SKIP_ON_ONE_COMMAND, id="a skip on one command"),
        pytest.param(TRUE_ON_ONE_COMMAND, id="skip true on one command"),
        pytest.param(SKIP_ON_ONE_JOB, id="a skip on one job"),
        pytest.param(ONLY_ANOTHER_HOOK, id="no such hook"),
        pytest.param(None, id="no Lefthook config"),
    ],
)
@pytest.mark.parametrize("hook", ["pre-commit", "pre-push"])
def test_the_warning_goes_once_no_hook_can_refuse_acceptance_tests(
    remote: Path, author: Path, hook: str, fixed: str | None
) -> None:
    push_lefthook(author, NO_SKIP.replace("pre-commit", hook))
    # In the check mode, so no init PR holds the first config.
    before = init(FakeInitGitHub(), remote, check=True)
    if fixed is None:
        run_git("rm", "--quiet", LEFTHOOK, cwd=author)
        run_git("commit", "--quiet", "--message", "Remove Lefthook", cwd=author)
        run_git("push", "--quiet", "origin", "main", cwd=author)
    else:
        push_lefthook(author, fixed.replace("pre-commit", hook))

    after = init(FakeInitGitHub(), remote, check=True)

    # FR-690-1.
    assert len(lefthook_warnings(before.warnings)) == 1
    assert lefthook_warnings(after.warnings) == []


def test_a_lefthook_config_that_isnt_valid_yaml_is_warned_about(
    remote: Path, author: Path
) -> None:
    push_lefthook(author, "pre-commit: [\n")

    result = init(FakeInitGitHub(), remote)

    # FR-690-1: the init script can't tell whether the hooks skip acceptance branches.
    warnings = lefthook_warnings(result.warnings)
    assert warnings
    assert all("acceptance/*" in x for x in warnings)


def test_the_default_branchs_config_is_the_one_warned_about(
    remote: Path, author: Path
) -> None:
    push_lefthook(author, NO_SKIP)
    github = FakeInitGitHub()
    # Its PR's branch keeps the first config.
    first = init(github, remote)
    push_lefthook(author, SKIP_ON_THE_HOOK)

    again = init(github, remote)

    # FR-690-1.
    assert len(lefthook_warnings(first.warnings)) == 1
    assert lefthook_warnings(again.warnings) == []


def test_a_config_only_on_the_init_prs_branch_is_warned_about(
    remote: Path, author: Path
) -> None:
    github = FakeInitGitHub()
    init(github, remote)
    run_git("fetch", "--quiet", "origin", INIT_BRANCH, cwd=author)
    run_git("switch", "--quiet", INIT_BRANCH, cwd=author)
    push_lefthook(author, NO_SKIP, INIT_BRANCH)

    again = init(github, remote)

    # FR-690-1.
    [warning] = lefthook_warnings(again.warnings)
    assert "pre-commit" in warning


def test_the_warning_doesnt_fail_the_check_mode_or_change_the_hook(
    remote: Path,
    author: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    push_lefthook(author, NO_SKIP)
    github = FakeInitGitHub()
    init(github, remote)
    merge_the_pr(github, author)
    # Once the checks workflow is on main, a second run sets up the merge queue.
    init(github, remote)
    use_github_for_the_check_command(github, remote, monkeypatch)

    command.main()

    out = capsys.readouterr().out
    # FR-690-1.
    [warning] = [x for x in out.splitlines() if LEFTHOOK in x]
    assert warning.startswith("Warning: ")
    # FR-57: a warning isn't a part the init script would set up.
    assert f"{REPO_NAME} is set up for the factory." in out
    # FR-56.
    assert file_on(remote, "main", LEFTHOOK) == NO_SKIP
