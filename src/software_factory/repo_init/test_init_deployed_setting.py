"""Tests of what the init script does with the `deployed` setting and the default
branch's name."""

from typing import TYPE_CHECKING

import pytest
import yaml

from software_factory.conftest import commit_file, run_git
from software_factory.repo_init import command
from software_factory.repo_init.conftest import (
    INIT_BRANCH,
    file_on,
    init,
    use_github_for_the_check_command,
)
from software_factory.repo_init.deploy_workflow import (
    DEPLOY_WORKFLOW_FILE,
    deploy_workflow,
)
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
    use_github_for_the_check_command(FakeInitGitHub(), remote, monkeypatch)

    # FR-98.
    with pytest.raises(SystemExit, match=r"software-factory\.toml.*deployed"):
        command.main()


def test_a_deploy_workflow_stays_when_the_project_isnt_deployed(
    remote: Path, author: Path
) -> None:
    (author / DEPLOY_WORKFLOW_FILE).parent.mkdir(parents=True)
    commit_file(author, DEPLOY_WORKFLOW_FILE, "name: Own\n")
    commit_file(author, SETTINGS, "deployed = false\n")
    run_git("push", "--quiet", "origin", "main", cwd=author)

    init(FakeInitGitHub(), remote)

    # FR-774-6.
    assert file_on(remote, INIT_BRANCH, DEPLOY_WORKFLOW_FILE) == "name: Own\n"


@pytest.mark.parametrize(
    ("branch", "pattern"),
    [("release+1", r"release\+1"), ("!main", r"\!main"), ("1.0", "1.0")],
)
def test_the_workflow_runs_on_a_branch_whose_name_has_a_special_character(
    branch: str, pattern: str
) -> None:
    workflow = yaml.safe_load(deploy_workflow(branch))

    # FR-774-3: GitHub reads the name as a pattern, and YAML reads it as text.
    # PyYAML reads the bare key `on` as True.
    assert workflow[True]["push"]["branches"] == [pattern]
    assert workflow["jobs"]["deploy"]["steps"][0]["with"]["ref"] == branch


def test_the_wait_for_the_server_has_a_time_limit() -> None:
    workflow = yaml.safe_load(deploy_workflow("main"))

    # TR-774-2.
    [step] = [
        step
        for step in workflow["jobs"]["deploy"]["steps"]
        if "ssh " in step.get("run", "")
    ]
    assert step["timeout-minutes"] > 0
