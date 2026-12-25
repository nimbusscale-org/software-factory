import asyncio
import os
import re
from typing import TYPE_CHECKING

import pytest

from software_factory.git.command import CommitId, git

if TYPE_CHECKING:
    from pathlib import Path

# A model sometimes ends a role without handing back a result that fits its result
# schema, and a second try passes. Any other failure, such as a failed assert, is a real
# one, so it gets no rerun.
NO_RESULT_MESSAGES = (
    "Failed to provide valid structured output",
    "ended without handing back a result",
)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Gives each test marked claude one rerun when the role hands back no result, and
    skips each test marked container unless FACTORY_CONTAINER_TESTS is 1."""
    rerun = pytest.mark.flaky(
        reruns=1, only_rerun=[re.escape(message) for message in NO_RESULT_MESSAGES]
    )
    # Meets CS-540-1.
    skip_container = pytest.mark.skip(
        reason="A container test, which runs only when FACTORY_CONTAINER_TESTS is 1."
    )
    run_container_tests = os.environ.get("FACTORY_CONTAINER_TESTS") == "1"
    for item in items:
        if item.get_closest_marker("claude") is not None:
            item.add_marker(rerun)
        if item.get_closest_marker("container") is not None and not run_container_tests:
            item.add_marker(skip_container)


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
    return asyncio.run(git(*args, cwd=cwd))


def commit_file(repo: Path, name: str, text: str) -> CommitId:
    (repo / name).write_text(text)
    run_git("add", "--all", cwd=repo)
    run_git("commit", "--quiet", "--message", f"Add {name}", cwd=repo)
    return CommitId(run_git("rev-parse", "HEAD", cwd=repo))


@pytest.fixture
def author(tmp_path: Path) -> Path:
    return make_author(tmp_path)


def make_author(folder: Path) -> Path:
    """Makes the project's remote in `remote.git`, and a clone of it in `author`, where
    a test plays someone pushing to the project."""
    seed = folder / "seed"
    seed.mkdir()
    run_git("init", "--quiet", cwd=seed)
    commit_file(seed, "README.md", "Example repo\n")
    run_git("clone", "--quiet", "--bare", str(seed), "remote.git", cwd=folder)
    run_git("clone", "--quiet", "remote.git", "author", cwd=folder)
    return folder / "author"


@pytest.fixture
def remote(author: Path) -> Path:
    return author.parent / "remote.git"
