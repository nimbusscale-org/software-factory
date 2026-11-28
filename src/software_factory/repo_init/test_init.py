import asyncio
import json
import shutil
from pathlib import Path

import pytest

from software_factory.config import factory_config
from software_factory.conftest import commit_file, run_git
from software_factory.git.working_copy import Remote
from software_factory.github.api import Repo
from software_factory.github.fake_board_setup import FakeLabel
from software_factory.loop.contract import make
from software_factory.repo_init import command
from software_factory.repo_init.command import (
    TEMPLATES,
    InitRequest,
    InitResult,
    init_repo,
)
from software_factory.repo_init.fake_init_github import REPO_NAME, FakeInitGitHub
from software_factory.repo_init.files import (
    MAKEFILE,
    SETTINGS_FILE,
    WORKFLOW_FILE,
    InitError,
)

REPO_ROOT = Path(__file__).parents[3]
INIT_BRANCH = "factory/init"
SPECS = ["docs/functional-spec.md", "docs/technical-spec.md"]
READS = {"ReadRepoToSetUp", "ReadBoard"}
# Every request that changes the repo on GitHub, or opens the PR.
REPO_WRITES = {"LinkRepo", "CreateLabel", "UpdateLabel", "DeleteLabel"}


def init(github: FakeInitGitHub, remote: Path, *, check: bool = False) -> InitResult:
    request = InitRequest(
        Repo.parse(REPO_NAME), Remote(str(remote)), REPO_ROOT / TEMPLATES, check=check
    )
    return asyncio.run(init_repo(github, request))


def file_on(remote: Path, ref: str, path: str) -> str | None:
    """The file as it stands on `ref`, or None when it's missing.

    Not git() from the workflow's code, which drops the last newline of what git prints.
    """

    async def show() -> str | None:
        executable = shutil.which("git")
        assert executable is not None
        process = await asyncio.create_subprocess_exec(
            *(executable, "show", f"{ref}:{path}"),
            cwd=remote,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await process.communicate()
        return stdout.decode() if process.returncode == 0 else None

    return asyncio.run(show())


def refs(remote: Path) -> str:
    return run_git("for-each-ref", "--format=%(refname) %(objectname)", cwd=remote)


def merge_the_pr(github: FakeInitGitHub, author: Path) -> None:
    run_git("fetch", "--quiet", "origin", INIT_BRANCH, cwd=author)
    run_git("merge", "--quiet", "--ff-only", "FETCH_HEAD", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)
    github.closed.update(p.number for p in github.pull_requests)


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
    assert file_on(remote, "main", SETTINGS_FILE) is None
    # FR-50.
    settings = json.loads(file_on(remote, INIT_BRANCH, SETTINGS_FILE) or "")
    marketplace = settings["extraKnownMarketplaces"]["software-factory"]
    assert marketplace["source"]["repo"] == "nimbusscale-org/software-factory"
    assert settings["enabledPlugins"]["software-factory@software-factory"] is True
    # FR-51, TD-15, TD-16, TD-19.
    workflow = file_on(remote, INIT_BRANCH, WORKFLOW_FILE) or ""
    board = factory_config().board
    assert f"https://github.com/orgs/{board.owner}/projects/{board.number}" in workflow
    assert "types: [opened]" in workflow
    assert "uses: actions/add-to-project@" in workflow
    assert "vars.SFE_BOARD_APP_ID" in workflow
    assert "secrets.SFE_BOARD_APP_PRIVATE_KEY" in workflow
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
    for target in ("setup", "check"):
        asyncio.run(make(target, checkout, "the checkout"))
    # FR-52.
    labels = github.repo_to_set_up.labels
    assert {(x.name, x.color, x.description) for x in labels} == factory_labels()
    # FR-53.
    assert github.repo_to_set_up in github.board.repos
    # FR-55, TD-20.
    assert set(github.operations) <= READS | REPO_WRITES | {"CreatePullRequest"}


def test_running_again_after_the_pr_merges_changes_nothing(
    remote: Path, author: Path
) -> None:
    github = FakeInitGitHub()
    init(github, remote)
    merge_the_pr(github, author)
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


def test_running_again_while_the_pr_is_open_changes_nothing(remote: Path) -> None:
    github = FakeInitGitHub()
    first = init(github, remote)
    github.operations.clear()
    before = refs(remote)

    again = init(github, remote)
    check = init(github, remote, check=True)

    # FR-56.
    assert again.lines == []
    assert again.pull_request == first.pull_request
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
        f"{SETTINGS_FILE} doesn't name the factory plugin's marketplace or turn on the"
        " factory plugin. It gets added."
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
    commit_file(author, SPECS[0], "# Functional spec\n\nDust Law's own.\n")
    commit_file(author, MAKEFILE, "setup:\n\tnpm ci\ncheck:\n\tnpm test\n")
    (author / ".claude").mkdir()
    own_settings = {
        "permissions": {"ask": ["Edit(/Makefile)"]},
        "extraKnownMarketplaces": {"software-factory": {"autoUpdate": True}},
    }
    commit_file(author, SETTINGS_FILE, json.dumps(own_settings))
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
    assert not any("label" in line for line in result.lines)
    assert not {"CreateLabel", "UpdateLabel", "DeleteLabel"} & set(github.operations)
    settings = json.loads(file_on(remote, INIT_BRANCH, SETTINGS_FILE) or "")
    assert settings["permissions"] == own_settings["permissions"]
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


def test_check_command_fails_when_the_repo_differs(
    remote: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = FakeInitGitHub()

    async def local_remote(_: Repo) -> Remote:
        return Remote(str(remote))

    monkeypatch.setattr(command, "gh_graphql", github)
    monkeypatch.setattr(command, "github_remote", local_remote)
    monkeypatch.setattr("sys.argv", ["init-repo", REPO_NAME, "--check"])
    monkeypatch.chdir(REPO_ROOT)

    with pytest.raises(SystemExit) as exit_info:
        command.main()

    # FR-57.
    assert exit_info.value.code == 1
    assert "It gets linked." in capsys.readouterr().out
    assert set(github.operations) <= READS


def test_repo_with_no_commits_is_refused_before_any_change(remote: Path) -> None:
    github = FakeInitGitHub(default_branch=None)

    with pytest.raises(InitError, match="has no commits") as error:
        init(github, remote)

    # FR-58.
    assert "Push a first commit" in str(error.value)
    assert github.operations == ["ReadRepoToSetUp"]


def test_settings_that_arent_utf_8_stop_the_script_with_a_reason(
    remote: Path, author: Path
) -> None:
    (author / ".claude").mkdir()
    (author / SETTINGS_FILE).write_bytes('{"name": "Lo\xefc"}'.encode("latin-1"))
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", "Add settings", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)
    github = FakeInitGitHub()

    # Bug: a settings file that wasn't UTF-8 crashed the script with a traceback.
    with pytest.raises(InitError, match="isn't UTF-8"):
        init(github, remote)
    assert not set(github.operations) - READS


def test_command_says_the_setup_waits_on_the_open_pr(
    remote: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = FakeInitGitHub()
    init(github, remote)

    async def local_remote(_: Repo) -> Remote:
        return Remote(str(remote))

    monkeypatch.setattr(command, "gh_graphql", github)
    monkeypatch.setattr(command, "github_remote", local_remote)
    monkeypatch.setattr("sys.argv", ["init-repo", REPO_NAME, "--check"])
    monkeypatch.chdir(REPO_ROOT)

    command.main()

    # Bug: while the init script's PR was open, the script said the repo was set up,
    # though nothing had reached its default branch.
    out = capsys.readouterr().out
    assert "take effect once it's merged" in out
    assert "is set up for the factory" not in out
