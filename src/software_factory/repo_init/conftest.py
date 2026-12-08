import asyncio
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.git.command import REPO_ENV_VARS
from software_factory.git.working_copy import Remote
from software_factory.github.api import Repo
from software_factory.repo_init import command
from software_factory.repo_init.command import (
    TEMPLATES,
    InitRequest,
    InitResult,
    init_repo,
)
from software_factory.repo_init.fake_init_github import (
    REPO_NAME,
    UPDATE_REPO,
    FakeInitGitHub,
)

if TYPE_CHECKING:
    import pytest

REPO_ROOT = Path(__file__).parents[3]
STARTED_AT = datetime(2026, 11, 28, 17, 46, 13, tzinfo=UTC)
INIT_BRANCH = "factory/init-20261128-174613"
SPECS = ["docs/functional-spec.md", "docs/technical-spec.md"]
READS = {"ReadRepoToSetUp", "ReadBoard", "ReadDefaultBranchRules"}
REPO_WRITES = {
    "LinkRepo",
    "CreateLabel",
    "UpdateLabel",
    "DeleteLabel",
    "CreateRepositoryRuleset",
    UPDATE_REPO,
}


def init(
    github: FakeInitGitHub,
    remote: Path,
    *,
    check: bool = False,
    started_at: datetime = STARTED_AT,
) -> InitResult:
    request = InitRequest(
        Repo.parse(REPO_NAME),
        Remote(str(remote)),
        REPO_ROOT / TEMPLATES,
        check=check,
        started_at=started_at,
    )
    return asyncio.run(init_repo(github, request, github.rest_patch))


def file_on(remote: Path, ref: str, path: str) -> str | None:
    """The file as it stands on `ref`, or None when it's missing.

    Not git() from the workflow's code, which drops the last newline of what git prints.
    So it leaves out REPO_ENV_VARS itself, as git() does.
    """

    async def show() -> str | None:
        executable = shutil.which("git")
        if executable is None:
            message = "git isn't on the PATH."
            raise FileNotFoundError(message)
        environment = {
            name: value
            for name, value in os.environ.items()
            if name not in REPO_ENV_VARS
        }
        process = await asyncio.create_subprocess_exec(
            *(executable, "show", f"{ref}:{path}"),
            cwd=remote,
            env=environment,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await process.communicate()
        return stdout.decode() if process.returncode == 0 else None

    return asyncio.run(show())


def refs(remote: Path) -> str:
    return run_git("for-each-ref", "--format=%(refname) %(objectname)", cwd=remote)


def tip(remote: Path, branch: str) -> str:
    return run_git("rev-parse", f"refs/heads/{branch}", cwd=remote)


def merge_the_pr(github: FakeInitGitHub, author: Path) -> None:
    run_git("fetch", "--quiet", "origin", INIT_BRANCH, cwd=author)
    run_git("merge", "--quiet", "--ff-only", "FETCH_HEAD", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)
    github.closed.update(p.number for p in github.pull_requests)


def use_github_for_the_check_command(
    github: FakeInitGitHub, remote: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Points the init script's command, run in its check mode, at the fakes."""

    async def local_remote(_: Repo) -> Remote:
        return Remote(str(remote))

    monkeypatch.setattr(command, "gh_graphql", github)
    monkeypatch.setattr(command, "gh_rest_patch", github.rest_patch)
    monkeypatch.setattr(command, "github_remote", local_remote)
    monkeypatch.setattr("sys.argv", ["init-repo", REPO_NAME, "--check"])
    monkeypatch.chdir(REPO_ROOT)
