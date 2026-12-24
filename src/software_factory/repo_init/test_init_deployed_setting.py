"""Tests of how the init script reads whether a project is deployed."""

from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.repo_init import command
from software_factory.repo_init.conftest import (
    INIT_BRANCH,
    file_on,
    init,
    refs,
    use_github_for_the_check_command,
)
from software_factory.repo_init.deploy_workflow import DEPLOY_WORKFLOW_FILE
from software_factory.repo_init.fake_init_github import FakeInitGitHub

if TYPE_CHECKING:
    from pathlib import Path

SETTINGS = "software-factory.toml"


def test_a_project_thats_deployed_while_the_pr_is_open_gets_the_workflow(
    remote: Path, author: Path
) -> None:
    github = FakeInitGitHub()
    commit_file(author, SETTINGS, "deployed = false\n")
    run_git("push", "--quiet", "origin", "main", cwd=author)
    init(github, remote)
    commit_file(author, SETTINGS, "deployed = true\n")
    run_git("push", "--quiet", "origin", "main", cwd=author)

    init(github, remote)

    # FR-774-2: the PR's branch still has the older settings file.
    assert file_on(remote, INIT_BRANCH, DEPLOY_WORKFLOW_FILE) is not None


def test_a_setting_that_isnt_valid_stops_the_init_script_with_the_reason(
    remote: Path, author: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    commit_file(author, SETTINGS, 'deployed = "yes"\n')
    run_git("push", "--quiet", "origin", "main", cwd=author)
    before = refs(remote)
    use_github_for_the_check_command(FakeInitGitHub(), remote, monkeypatch)

    # FR-98.
    with pytest.raises(SystemExit, match=r"software-factory\.toml.*deployed"):
        command.main()
    assert refs(remote) == before
