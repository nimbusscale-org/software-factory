import asyncio
import os
import re
import shutil
from typing import TYPE_CHECKING

import pytest

from software_factory.git.command import (
    GITHUB_TOKEN_VARIABLES,
    REPO_ENV_VARS,
    CommitId,
    GitError,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

# A model sometimes ends a role without handing back a result that fits its result
# schema, and a second try passes. Any other failure, such as a failed assert, is a real
# one, so it gets no rerun.
NO_RESULT_MESSAGES = (
    "Failed to provide valid structured output",
    "ended without handing back a result",
)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Gives each test marked claude one rerun when the role hands back no result."""
    rerun = pytest.mark.flaky(
        reruns=1, only_rerun=[re.escape(message) for message in NO_RESULT_MESSAGES]
    )
    for item in items:
        if item.get_closest_marker("claude") is not None:
            item.add_marker(rerun)


@pytest.fixture(autouse=True)
def git_config(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Gives git an identity of its own, and keeps the machine's git config out."""
    # Not in tmp_path, which some tests list.
    config = tmp_path_factory.mktemp("git") / "gitconfig"
    config.write_text(
        "[user]\n\tname = Test\n\temail = test@localhost\n"
        "[init]\n\tdefaultBranch = main\n"
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def run_git(*args: str, cwd: Path) -> str:
    """Hands back what git printed, as it printed it, with any trailing newline, so a
    test can compare a file `git show` prints with the text it wrote."""
    return asyncio.run(git_as_printed(args, cwd))


async def git_as_printed(args: Sequence[str], cwd: Path) -> str:
    # Git sets GIT_DIR and the other variables in REPO_ENV_VARS for its hooks. So
    # without dropping them, git run from a hook, such as one that runs the tests,
    # works in the hook's repo.
    env = {
        name: value
        for name, value in os.environ.items()
        if name not in REPO_ENV_VARS | GITHUB_TOKEN_VARIABLES
    }
    env["GIT_TERMINAL_PROMPT"] = "0"
    executable = shutil.which("git")
    if executable is None:
        message = "git isn't installed, or isn't on the PATH."
        raise GitError(message)
    process = await asyncio.create_subprocess_exec(
        executable,
        *args,
        cwd=cwd,
        env=env,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    if process.returncode != 0:
        error = stderr.decode(errors="replace").strip()
        message = f"git {' '.join(args)} failed: {error}"
        raise GitError(message)
    return stdout.decode()


def commit_file(repo: Path, name: str, text: str) -> CommitId:
    (repo / name).write_text(text)
    run_git("add", "--all", cwd=repo)
    run_git("commit", "--quiet", "--message", f"Add {name}", cwd=repo)
    return CommitId(run_git("rev-parse", "HEAD", cwd=repo).strip())


@pytest.fixture
def author(tmp_path: Path) -> Path:
    """A clone of the remote, where a test plays someone pushing to the project."""
    seed = tmp_path / "seed"
    seed.mkdir()
    run_git("init", "--quiet", cwd=seed)
    commit_file(seed, "README.md", "Example repo\n")
    run_git("clone", "--quiet", "--bare", str(seed), "remote.git", cwd=tmp_path)
    run_git("clone", "--quiet", "remote.git", "author", cwd=tmp_path)
    return tmp_path / "author"


@pytest.fixture
def remote(author: Path) -> Path:
    return author.parent / "remote.git"
