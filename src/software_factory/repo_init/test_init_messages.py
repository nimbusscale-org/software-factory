from typing import TYPE_CHECKING

import pytest

from software_factory.repo_init import command
from software_factory.repo_init.conftest import (
    INIT_BRANCH,
    READS,
    file_on,
    init,
    merge_the_pr,
    use_github_for_the_check_command,
)
from software_factory.repo_init.fake_init_github import REPO_NAME, FakeInitGitHub
from software_factory.repo_init.files import (
    MAKEFILE,
    WORKFLOW_FILE,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_check_command_fails_when_the_repo_differs(
    remote: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = FakeInitGitHub()

    use_github_for_the_check_command(github, remote, monkeypatch)

    with pytest.raises(SystemExit) as exit_info:
        command.main()

    # FR-57.
    assert exit_info.value.code == 1
    assert "It gets linked." in capsys.readouterr().out
    assert set(github.operations) <= READS


def test_private_repo_is_set_up_with_a_warning_about_the_board(remote: Path) -> None:
    github = FakeInitGitHub(private=True)

    check = init(github, remote, check=True)
    result = init(github, remote)

    # FR-60.
    expected = (
        f"{REPO_NAME} is private. On GitHub Free, a private repo's GitHub Actions"
        " workflows can't read the organization's secrets, so its add-to-board"
        " workflow can't add new issues to the board."
    )
    assert check.warnings == [expected]
    assert result.warnings == [expected]
    assert expected not in result.lines
    assert len(github.pull_requests) == 1
    assert file_on(remote, INIT_BRANCH, WORKFLOW_FILE) is not None
    assert github.repo_to_set_up in github.board.repos


def test_check_command_passes_on_a_set_up_private_repo_and_warns(
    remote: Path,
    author: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = FakeInitGitHub(private=True)
    init(github, remote)
    merge_the_pr(github, author)

    use_github_for_the_check_command(github, remote, monkeypatch)

    command.main()

    # FR-60, FR-57.
    out = capsys.readouterr().out
    assert f"Warning: {REPO_NAME} is private." in out
    assert f"{REPO_NAME} is set up for the factory." in out


def test_added_makefile_says_its_check_and_test_do_nothing(remote: Path) -> None:
    github = FakeInitGitHub()

    check = init(github, remote, check=True)
    result = init(github, remote)

    # FR-102.
    expected = (
        f"{MAKEFILE} is missing. It gets added, with setup, check and test targets."
        " Its check target does nothing until the project gives it its checks, and"
        " its test target does nothing until the project gives it its tests."
    )
    assert expected in check.lines
    assert expected in result.lines
    [pull_request] = github.pull_requests
    assert expected in pull_request.body
