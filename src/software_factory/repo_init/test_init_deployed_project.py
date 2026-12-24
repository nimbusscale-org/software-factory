"""Tests of what the init script does for a project whose settings say it's deployed."""

from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.loop.settings import project_settings
from software_factory.repo_init.conftest import (
    INIT_BRANCH,
    file_on,
    init,
    merge_the_pr,
    refs,
)
from software_factory.repo_init.fake_init_github import REPO_NAME, FakeInitGitHub

if TYPE_CHECKING:
    from pathlib import Path

DEPLOY_FILE = ".github/workflows/deploy.yml"
SETTINGS = "software-factory.toml"
DEPLOYED = "deployed = true\n"
NOT_DEPLOYED = "deployed = false\n"
DOCKERFILE = "FROM scratch\n"


def push(author: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (author / name).parent.mkdir(parents=True, exist_ok=True)
        commit_file(author, name, text)
    run_git("push", "--quiet", "origin", "main", cwd=author)


def lines_about_the_workflow(lines: list[str]) -> list[str]:
    return [line for line in lines if DEPLOY_FILE in line]


def dockerfile_warnings(warnings: list[str]) -> list[str]:
    return [warning for warning in warnings if "Dockerfile" in warning]


def secrets_warnings(warnings: list[str]) -> list[str]:
    return [
        warning
        for warning in warnings
        if "deploy workflow" in warning and "secrets" in warning
    ]


def test_a_project_sets_that_its_deployed() -> None:
    # FR-774-1.
    assert project_settings(DEPLOYED).deployed is True
    assert project_settings(NOT_DEPLOYED).deployed is False


def test_a_deployed_project_gets_the_deploy_workflow_through_the_pr(
    remote: Path, author: Path
) -> None:
    push(author, {"Dockerfile": DOCKERFILE, SETTINGS: DEPLOYED})
    github = FakeInitGitHub()
    before = refs(remote)

    check = init(github, remote, check=True)
    refs_after_check = refs(remote)
    result = init(github, remote)

    expected = f"{DEPLOY_FILE} is missing. It gets added."
    # FR-57.
    assert lines_about_the_workflow(check.lines) == [expected]
    assert refs_after_check == before
    # FR-774-2.
    assert lines_about_the_workflow(result.lines) == [expected]
    assert file_on(remote, INIT_BRANCH, DEPLOY_FILE) is not None
    # FR-58.
    assert file_on(remote, "main", DEPLOY_FILE) is None
    [pull_request] = github.pull_requests
    assert expected in pull_request.body


def test_only_a_deployed_project_gets_the_workflow_and_its_warnings(
    remote: Path, author: Path
) -> None:
    push(author, {SETTINGS: NOT_DEPLOYED})
    off = init(FakeInitGitHub(private=True), remote, check=True)
    push(author, {SETTINGS: DEPLOYED})
    on = init(FakeInitGitHub(private=True), remote, check=True)

    # FR-774-2.
    assert lines_about_the_workflow(off.lines) == []
    assert len(lines_about_the_workflow(on.lines)) == 1
    # FR-774-4.
    assert dockerfile_warnings(off.warnings) == []
    assert len(dockerfile_warnings(on.warnings)) == 1
    # FR-774-5.
    assert secrets_warnings(off.warnings) == []
    assert len(secrets_warnings(on.warnings)) == 1


def test_a_deploy_workflow_that_differs_is_replaced_and_then_left_alone(
    remote: Path, author: Path
) -> None:
    push(
        author,
        {"Dockerfile": DOCKERFILE, SETTINGS: DEPLOYED, DEPLOY_FILE: "name: Deploy\n"},
    )
    github = FakeInitGitHub()

    first = init(github, remote)
    merge_the_pr(github, author)
    again = init(github, remote, check=True)

    # FR-774-2.
    assert lines_about_the_workflow(first.lines) == [
        f"{DEPLOY_FILE} differs from the init script's. It gets replaced."
    ]
    assert file_on(remote, "main", DEPLOY_FILE) != "name: Deploy\n"
    # FR-56.
    assert lines_about_the_workflow(again.lines) == []


@pytest.mark.parametrize("check", [True, False])
def test_a_deployed_project_with_no_dockerfile_at_its_root_is_warned_about(
    remote: Path, author: Path, *, check: bool
) -> None:
    push(author, {SETTINGS: DEPLOYED, "tools/Dockerfile": DOCKERFILE})

    without = init(FakeInitGitHub(), remote, check=check)

    # FR-774-4.
    [warning] = dockerfile_warnings(without.warnings)
    assert REPO_NAME in warning
    # FR-774-2.
    assert len(lines_about_the_workflow(without.lines)) == 1


def test_a_dockerfile_at_the_root_clears_the_warning(
    remote: Path, author: Path
) -> None:
    push(author, {SETTINGS: DEPLOYED})
    without = init(FakeInitGitHub(), remote, check=True)
    push(author, {"Dockerfile": DOCKERFILE})
    with_one = init(FakeInitGitHub(), remote, check=True)

    # FR-774-4.
    assert len(dockerfile_warnings(without.warnings)) == 1
    assert dockerfile_warnings(with_one.warnings) == []


@pytest.mark.parametrize("check", [True, False])
def test_a_private_deployed_project_is_warned_about_the_secrets(
    remote: Path, author: Path, *, check: bool
) -> None:
    push(author, {"Dockerfile": DOCKERFILE, SETTINGS: DEPLOYED})

    public = init(FakeInitGitHub(), remote, check=True)
    private = init(FakeInitGitHub(private=True), remote, check=check)

    # FR-774-5.
    assert secrets_warnings(public.warnings) == []
    [warning] = secrets_warnings(private.warnings)
    assert REPO_NAME in warning
    assert "private" in warning
    # FR-774-2.
    assert len(lines_about_the_workflow(private.lines)) == 1
