import asyncio
import json
from pathlib import Path

import pytest

from software_factory.config import factory_config
from software_factory.conftest import commit_file, run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.github.fake_board_setup import FakeLabel
from software_factory.loop.contract import TargetFolder, has_target, make
from software_factory.repo_init.command import TEMPLATES
from software_factory.repo_init.conftest import (
    INIT_BRANCH,
    READS,
    REPO_ROOT,
    REPO_WRITES,
    SPECS,
    file_on,
    init,
    merge_the_pr,
    refs,
)
from software_factory.repo_init.fake_init_github import REPO_NAME, FakeInitGitHub
from software_factory.repo_init.files import (
    CLAUDE_SETTINGS_FILE,
    MAKEFILE,
    MARKETPLACE,
    STANDARDS_PLUGIN,
    WORKFLOW_FILE,
    InitError,
)


def factory_labels() -> set[tuple[str, str, str]]:
    labels = factory_config().labels
    return {(name, x.color, x.description) for name, x in labels.items()}


def test_init_sets_up_a_new_repo_through_a_pr(remote: Path, tmp_path: Path) -> None:
    github = FakeInitGitHub()

    result = init(github, remote)

    # FR-58.
    [pull_request] = github.pull_requests
    assert (pull_request.head, pull_request.base) == (INIT_BRANCH, "main")
    assert result.pull_request is not None
    assert result.pull_request.number == pull_request.number
    assert file_on(remote, "main", CLAUDE_SETTINGS_FILE) is None
    # FR-50.
    settings = json.loads(file_on(remote, INIT_BRANCH, CLAUDE_SETTINGS_FILE) or "")
    marketplace = settings["extraKnownMarketplaces"]["software-factory"]
    assert marketplace["source"]["repo"] == "nimbusscale-org/software-factory"
    assert (
        settings["enabledPlugins"]["software-factory-standards@software-factory"]
        is True
    )
    # FR-51.
    workflow = file_on(remote, INIT_BRANCH, WORKFLOW_FILE) or ""
    board = factory_config().board
    assert f"https://github.com/orgs/{board.owner}/projects/{board.number}" in workflow
    assert "types: [opened]" in workflow
    assert "uses: actions/add-to-project@" in workflow
    assert "client-id: ${{ vars.SFE_BOARD_APP_CLIENT_ID }}" in workflow
    assert "app-id:" not in workflow
    assert "private-key: ${{ secrets.SFE_BOARD_APP_PRIVATE_KEY }}" in workflow
    # FR-54.
    for spec in SPECS:
        template = (REPO_ROOT / TEMPLATES / Path(spec).name).read_text()
        assert file_on(remote, INIT_BRANCH, spec) == template
    checkout = tmp_path / "checkout"
    run_git(
        "clone",
        "--quiet",
        "--branch",
        INIT_BRANCH,
        str(remote),
        str(checkout),
        cwd=tmp_path,
    )
    in_checkout = TargetFolder(checkout, "the checkout", FAKE_ROLE_USERS.implementer)
    for target in ("setup", "check", "test"):
        asyncio.run(make(target, in_checkout))
    # FR-54, FR-65, FR-801-1.
    assert asyncio.run(has_target("test", in_checkout))
    assert asyncio.run(has_target("check", in_checkout))
    # FR-52.
    labels = github.repo_to_set_up.labels
    assert {(x.name, x.color, x.description) for x in labels} == factory_labels()
    # FR-53.
    assert github.repo_to_set_up in github.board.repos
    # FR-97, TD-20.
    assert set(github.operations) <= READS | REPO_WRITES | {"CreatePullRequest"}
    # FR-60.
    assert result.warnings == []


def test_running_again_after_the_pr_merges_changes_nothing(
    remote: Path, author: Path
) -> None:
    github = FakeInitGitHub()
    init(github, remote)
    merge_the_pr(github, author)
    init(github, remote)
    github.operations.clear()
    before = refs(remote)

    again = init(github, remote)
    check = init(github, remote, check=True)

    # FR-56.
    assert again.lines == []
    assert again.pull_request is None
    assert refs(remote) == before
    assert len(github.pull_requests) == 1
    assert set(github.operations) <= READS
    # FR-57.
    assert check.lines == []


def test_check_lists_what_it_would_set_up_and_changes_nothing(remote: Path) -> None:
    github = FakeInitGitHub()
    before = refs(remote)
    labels_before = list(github.repo_to_set_up.labels)

    result = init(github, remote, check=True)

    # FR-57.
    assert f"{REPO_NAME} isn't linked to the board. It gets linked." in result.lines
    assert f"{REPO_NAME} has no label 'factory'. It gets created." in result.lines
    expected = (
        f"{CLAUDE_SETTINGS_FILE} doesn't name the factory's marketplace, update the"
        " factory's plugins automatically, turn on the standards plugin, turn on the"
        " operations plugin, have the allow rule Bash(gh pr merge:*), have the ask rule"
        " Edit(/.claude/settings.json) or have the ask rule Edit(/.claude/hooks/**)."
        " It gets added."
    )
    assert expected in result.lines
    assert f"{WORKFLOW_FILE} is missing. It gets added." in result.lines
    assert f"{SPECS[0]} is missing. It gets added." in result.lines
    assert any(line.startswith(f"{MAKEFILE} is missing.") for line in result.lines)
    assert set(github.operations) <= READS
    assert refs(remote) == before
    assert github.board.repos == []
    assert github.repo_to_set_up.labels == labels_before
    assert github.pull_requests == []


def test_parts_already_set_up_are_left_as_they_are(remote: Path, author: Path) -> None:
    (author / "docs").mkdir()
    commit_file(author, SPECS[0], "# Functional spec\n\nThe example repo's own.\n")
    commit_file(author, MAKEFILE, "setup:\n\tnpm ci\ncheck:\n\tnpm test\n")
    (author / ".claude").mkdir()
    own_settings = {
        "permissions": {"ask": ["Edit(/Makefile)"]},
        "extraKnownMarketplaces": {"software-factory": {"autoUpdate": True}},
    }
    commit_file(author, CLAUDE_SETTINGS_FILE, json.dumps(own_settings))
    run_git("push", "--quiet", "origin", "main", cwd=author)
    github = FakeInitGitHub()
    labels = factory_config().labels
    github.repo_to_set_up.labels = [
        FakeLabel(name, x.color, x.description) for name, x in labels.items()
    ]

    result = init(github, remote)

    # FR-56.
    assert file_on(remote, INIT_BRANCH, SPECS[0]) == (author / SPECS[0]).read_text()
    assert file_on(remote, INIT_BRANCH, MAKEFILE) == (author / MAKEFILE).read_text()
    # FR-102.
    assert not any("target does nothing" in line for line in result.lines)
    # FR-56.
    assert not any("label" in line for line in result.lines)
    assert not {"CreateLabel", "UpdateLabel", "DeleteLabel"} & set(github.operations)
    settings = json.loads(file_on(remote, INIT_BRANCH, CLAUDE_SETTINGS_FILE) or "")
    assert "Edit(/Makefile)" in settings["permissions"]["ask"]
    assert settings["extraKnownMarketplaces"]["software-factory"]["autoUpdate"] is True
    # FR-54.
    assert file_on(remote, INIT_BRANCH, SPECS[1]) is not None


def test_workflow_that_differs_is_replaced(remote: Path, author: Path) -> None:
    (author / ".github" / "workflows").mkdir(parents=True)
    commit_file(author, WORKFLOW_FILE, "name: Add to board\n")
    run_git("push", "--quiet", "origin", "main", cwd=author)
    github = FakeInitGitHub()

    result = init(github, remote)

    # FR-51.
    expected = f"{WORKFLOW_FILE} differs from the init script's. It gets replaced."
    assert expected in result.lines
    assert "actions/add-to-project@" in (
        file_on(remote, INIT_BRANCH, WORKFLOW_FILE) or ""
    )


def test_repo_with_no_commits_is_refused_before_any_change(remote: Path) -> None:
    github = FakeInitGitHub(default_branch=None)

    # TR-37, FR-98.
    with pytest.raises(InitError, match="has no commits") as error:
        init(github, remote)
    assert "Push a first commit" in str(error.value)
    assert github.operations == ["ReadRepoToSetUp"]


def test_settings_that_arent_utf_8_stop_the_script_with_a_reason(
    remote: Path, author: Path
) -> None:
    (author / ".claude").mkdir()
    (author / CLAUDE_SETTINGS_FILE).write_bytes('{"name": "Lo\xefc"}'.encode("latin-1"))
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", "Add settings", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)
    github = FakeInitGitHub()

    # Bug: a `.claude/settings.json` that wasn't UTF-8 crashed the script with a
    # traceback.
    with pytest.raises(InitError, match="isn't UTF-8"):
        init(github, remote)
    assert not set(github.operations) - READS


def test_the_marketplace_renames_the_old_plugin_name_to_the_standards_plugin() -> None:
    marketplace = json.loads(
        (REPO_ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8")
    )

    # Bug: a project set up before the standards plugin's rename turned on a plugin
    # the marketplace didn't list, which Claude Code reports as an error.
    assert f"{marketplace['renames']['software-factory']}@{MARKETPLACE}" == (
        STANDARDS_PLUGIN
    )
