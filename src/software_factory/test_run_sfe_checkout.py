"""Tests of how `tools/run-sfe.sh --checkout` cleans up after the acceptance test writer
in the owner's checkout, with stand-ins for docker and gh on the PATH."""

from typing import TYPE_CHECKING

import pytest

from software_factory import test_run_sfe_resume
from software_factory.conftest import commit_file, run_git
from software_factory.test_run_sfe_resume import (
    FAKE_DOCKER,
    REPO,
    Ended,
    make_run,
    run_sfe,
)

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe_resume.main_version

BRANCH = "acceptance/issue-1"
TEST_FILE = "test_example.py"
WRITERS_MESSAGE = "Add the acceptance tests\n\nWritten-by: acceptance-test-writer"

# `docker run` first writes the checkout's acceptance branches to BRANCHES_AT_START.
DOCKER_THAT_LISTS_BRANCHES = FAKE_DOCKER.replace(
    "#!/usr/bin/env bash\n",
    """#!/usr/bin/env bash
if [[ "$1" == run ]]; then
  git -C "$CHECKOUT" branch --list 'acceptance/*' > "$BRANCHES_AT_START"
fi
""",
    1,
)


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """The owner's checkout of the issue's repo, with a bare repo as its origin."""
    seed = tmp_path / "project-seed"
    seed.mkdir()
    run_git("init", "--quiet", cwd=seed)
    (seed / ".gitignore").write_text("node_modules/\n")
    commit_file(seed, "README.md", "The project.\n")
    origin = tmp_path / f"{REPO}.git"
    origin.parent.mkdir()
    run_git("clone", "--quiet", "--bare", str(seed), str(origin), cwd=tmp_path)
    run_git("clone", "--quiet", str(origin), "owners-checkout", cwd=tmp_path)
    return tmp_path / "owners-checkout"


def commit_test(folder: Path, text: str, message: str = WRITERS_MESSAGE) -> None:
    (folder / TEST_FILE).write_text(text)
    run_git("add", "--all", cwd=folder)
    run_git("commit", "--quiet", "--message", message, cwd=folder)


def add_worktree(
    checkout: Path, branch: str = BRANCH, message: str = WRITERS_MESSAGE
) -> Path:
    """Makes a worktree outside the checkout, on a branch whose one commit is pushed."""
    worktree = checkout.parent / "worktrees" / branch.replace("/", "-")
    run_git("worktree", "add", "--quiet", "-b", branch, str(worktree), cwd=checkout)
    commit_test(worktree, "def test_example() -> None: ...\n", message)
    run_git("push", "--quiet", "origin", branch, cwd=worktree)
    return worktree


def has_branch(repo: Path, branch: str = BRANCH) -> bool:
    return bool(run_git("branch", "--list", branch, cwd=repo))


def start(tmp_path: Path, checkout: Path) -> Ended:
    """Starts a new run on issue 1, and hands back how it ended, once it's checked that
    the script took --checkout as its own option and started the SFE."""
    ended = run_sfe(tmp_path, "--checkout", str(checkout), REPO, "1")
    assert ended.returncode == 0, ended.stderr
    assert ended.docker_args is not None
    assert ended.docker_args[-2:] == [REPO, "1"]
    assert "--checkout" not in ended.docker_args
    return ended


def lines_about_the_branch(ended: Ended) -> str:
    return "\n".join(line for line in ended.stderr.splitlines() if BRANCH in line)


def test_removes_the_writers_worktree_and_local_branch(
    tmp_path: Path, checkout: Path
) -> None:
    worktree = add_worktree(checkout)
    (worktree / "node_modules").mkdir()
    (worktree / "node_modules" / "package.js").write_text("Ignored by git.\n")

    start(tmp_path, checkout)

    # FR-698-1: files git ignores aren't work to keep.
    assert not worktree.exists()
    assert str(worktree) not in run_git("worktree", "list", cwd=checkout)
    assert not has_branch(checkout)
    # FR-698-1: only the local branch goes, not the one on GitHub.
    assert has_branch(tmp_path / f"{REPO}.git")


def test_cleans_up_before_the_sfe_starts(
    tmp_path: Path, checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(test_run_sfe_resume, "FAKE_DOCKER", DOCKER_THAT_LISTS_BRANCHES)
    add_worktree(checkout)
    branches_at_start = tmp_path / "branches-at-start"

    ended = run_sfe(
        tmp_path,
        "--checkout",
        str(checkout),
        REPO,
        "1",
        CHECKOUT=str(checkout),
        BRANCHES_AT_START=str(branches_at_start),
    )

    assert ended.returncode == 0, ended.stderr
    # FR-698-1: the cleanup is done when the run starts, not when it ends.
    assert branches_at_start.read_text() == ""


@pytest.mark.parametrize("folder_deleted", [False, True])
def test_removes_the_local_branch_when_its_worktree_is_gone(
    tmp_path: Path, checkout: Path, *, folder_deleted: bool
) -> None:
    worktree = add_worktree(checkout)
    if folder_deleted:
        # git still lists the worktree when only its folder was deleted.
        worktree.rename(tmp_path / "moved-away")
    else:
        run_git("worktree", "remove", str(worktree), cwd=checkout)

    start(tmp_path, checkout)

    # FR-698-1.
    assert not has_branch(checkout)


def test_compares_with_the_branch_as_it_is_on_github(
    tmp_path: Path, checkout: Path
) -> None:
    worktree = add_worktree(checkout)
    # The checkout's own record of the branch on GitHub is missing.
    run_git("update-ref", "-d", f"refs/remotes/origin/{BRANCH}", cwd=checkout)
    # Someone else's later commit is on GitHub only.
    run_git(
        "clone", "--quiet", "--branch", BRANCH, f"{REPO}.git", "other", cwd=tmp_path
    )
    commit_file(tmp_path / "other", "test_other.py", "def test_other() -> None: ...\n")
    run_git("push", "--quiet", "origin", BRANCH, cwd=tmp_path / "other")

    start(tmp_path, checkout)

    # FR-698-1: all the work in the worktree is on GitHub.
    assert not worktree.exists()
    assert not has_branch(checkout)


def test_leaves_another_issues_worktree(tmp_path: Path, checkout: Path) -> None:
    worktree = add_worktree(checkout)
    others_branch = "acceptance/issue-12"
    others_worktree = add_worktree(checkout, others_branch)

    start(tmp_path, checkout)

    # FR-698-1: only the worktree and the branch for the run's issue go.
    assert not worktree.exists()
    assert others_worktree.exists()
    assert has_branch(checkout, others_branch)


@pytest.mark.parametrize("changed_file", [TEST_FILE, "test_new.py"])
def test_leaves_a_worktree_with_work_not_committed(
    tmp_path: Path, checkout: Path, changed_file: str
) -> None:
    worktree = add_worktree(checkout)
    (worktree / changed_file).write_text("Not committed yet.\n")

    ended = start(tmp_path, checkout)

    # FR-698-1: the work is only in the worktree.
    assert (worktree / changed_file).read_text() == "Not committed yet.\n"
    assert has_branch(checkout)
    # FR-698-2.
    assert "not committed" in lines_about_the_branch(ended)


@pytest.mark.parametrize("with_worktree", [True, False])
def test_leaves_a_branch_with_a_commit_not_pushed(
    tmp_path: Path, checkout: Path, *, with_worktree: bool
) -> None:
    worktree = add_worktree(checkout)
    commit_test(worktree, "def test_changed() -> None: ...\n")
    if not with_worktree:
        run_git("worktree", "remove", str(worktree), cwd=checkout)

    ended = start(tmp_path, checkout)

    # FR-698-1: the last commit is only in the checkout.
    assert worktree.exists() == with_worktree
    assert has_branch(checkout)
    # FR-698-2.
    assert "not pushed" in lines_about_the_branch(ended)


def test_leaves_a_branch_whose_last_commit_isnt_the_writers(
    tmp_path: Path, checkout: Path
) -> None:
    worktree = add_worktree(checkout, message="Add the owner's tests")

    ended = start(tmp_path, checkout)

    # FR-698-1: the worktree and the branch aren't the acceptance test writer's.
    assert worktree.exists()
    assert has_branch(checkout)
    # FR-698-2.
    assert "acceptance test writer" in lines_about_the_branch(ended)


def test_starts_the_run_when_origin_cant_be_reached(
    tmp_path: Path, checkout: Path
) -> None:
    worktree = add_worktree(checkout)
    run_git("remote", "set-url", "origin", str(tmp_path / "gone.git"), cwd=checkout)

    # FR-698-3: start checks that the SFE started.
    ended = start(tmp_path, checkout)

    # FR-698-1: nothing shows that the work is on GitHub.
    assert worktree.exists()
    assert has_branch(checkout)
    # FR-698-2.
    assert lines_about_the_branch(ended)


def test_starts_the_run_when_git_cant_remove_the_worktree(
    tmp_path: Path, checkout: Path
) -> None:
    # git never removes a repo's main worktree.
    run_git("switch", "--quiet", "--create", BRANCH, cwd=checkout)
    commit_test(checkout, "def test_example() -> None: ...\n")
    run_git("push", "--quiet", "origin", BRANCH, cwd=checkout)

    # FR-698-3: start checks that the SFE started.
    ended = start(tmp_path, checkout)

    assert (checkout / TEST_FILE).exists()
    assert has_branch(checkout)
    # FR-698-2.
    assert lines_about_the_branch(ended)


@pytest.mark.parametrize("flag", ["--resume", "--review", "--plan"])
def test_checkout_is_refused_without_a_new_run(
    tmp_path: Path, checkout: Path, flag: str
) -> None:
    make_run(tmp_path)
    worktree = add_worktree(checkout)

    ended = run_sfe(tmp_path, "--checkout", str(checkout), flag, REPO, "1")

    # FR-698-1: only a new run on an issue cleans up.
    assert ended.returncode != 0
    assert ended.docker_args is None
    assert "--checkout" in ended.stderr
    assert flag in ended.stderr
    assert worktree.exists()
    assert has_branch(checkout)
