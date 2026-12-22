"""Tests of what `tools/run-sfe.sh --checkout` leaves in the owner's checkout, with
stand-ins for docker and gh on the PATH."""

import shutil
from typing import TYPE_CHECKING

from software_factory import test_run_sfe_checkout, test_run_sfe_resume
from software_factory.conftest import run_git
from software_factory.test_run_sfe_checkout import (
    BRANCH,
    add_worktree,
    has_branch,
    lines_about_the_branch,
    start,
)
from software_factory.test_run_sfe_resume import REPO, run_sfe

if TYPE_CHECKING:
    from pathlib import Path

# pytest uses this autouse fixture only when the module holds it, so it isn't unused.
main_version = test_run_sfe_resume.main_version
checkout = test_run_sfe_checkout.checkout


def test_leaves_a_checkout_of_another_repo(tmp_path: Path, checkout: Path) -> None:
    worktree = add_worktree(checkout)
    others_origin = tmp_path / "example-org" / "other-repo.git"
    (tmp_path / f"{REPO}.git").rename(others_origin)
    run_git("remote", "set-url", "origin", str(others_origin), cwd=checkout)

    ended = start(tmp_path, checkout)

    # FR-698-1: the checkout isn't one of the issue's repo.
    assert worktree.exists()
    assert has_branch(checkout)
    # FR-698-2.
    assert f"origin isn't {REPO}" in lines_about_the_branch(ended)


def test_leaves_a_branch_that_isnt_on_github(tmp_path: Path, checkout: Path) -> None:
    worktree = add_worktree(checkout)
    run_git("branch", "-D", BRANCH, cwd=tmp_path / f"{REPO}.git")

    ended = start(tmp_path, checkout)

    # FR-698-1: the checkout's own record of the branch on GitHub is out of date.
    assert worktree.exists()
    assert has_branch(checkout)
    # FR-698-2.
    assert "not pushed" in lines_about_the_branch(ended)


def test_leaves_a_worktree_when_git_cant_fetch(tmp_path: Path, checkout: Path) -> None:
    worktree = add_worktree(checkout)
    (tmp_path / f"{REPO}.git").rename(tmp_path / "gone.git")

    ended = start(tmp_path, checkout)

    # FR-698-3.
    assert ended.docker_args is not None
    # FR-698-1: nothing shows that the work is on GitHub.
    assert worktree.exists()
    assert has_branch(checkout)
    # FR-698-2.
    assert "can't fetch" in lines_about_the_branch(ended)


def test_leaves_an_untracked_file_that_the_git_config_hides(
    tmp_path: Path, checkout: Path
) -> None:
    worktree = add_worktree(checkout)
    run_git("config", "status.showUntrackedFiles", "no", cwd=checkout)
    (worktree / "test_new.py").write_text("Not committed yet.\n")

    ended = start(tmp_path, checkout)

    # FR-698-1: the file is only in the worktree.
    assert (worktree / "test_new.py").exists()
    assert has_branch(checkout)
    # FR-698-2.
    assert "not committed" in lines_about_the_branch(ended)


def test_starts_the_run_when_theres_no_checkout_at_the_path(tmp_path: Path) -> None:
    ended = start(tmp_path, tmp_path / "no-such-checkout")

    # FR-698-3.
    assert ended.docker_args is not None
    # FR-698-2.
    assert "no-such-checkout" in lines_about_the_branch(ended)


def test_checkout_is_refused_with_another_entrypoint(
    tmp_path: Path, checkout: Path
) -> None:
    worktree = add_worktree(checkout)

    ended = run_sfe(
        tmp_path, "--checkout", str(checkout), "--entrypoint", "pytest", REPO, "1"
    )

    # FR-698-1: pytest in the SFE isn't a new run on the issue.
    assert ended.returncode != 0
    assert ended.docker_args is None
    assert "--entrypoint" in ended.stderr
    assert worktree.exists()


def test_starts_the_run_when_origin_never_answers(
    tmp_path: Path, checkout: Path
) -> None:
    worktree = add_worktree(checkout)
    run_git("remote", "set-url", "origin", f"git@github.com:{REPO}.git", cwd=checkout)
    # A stand-in for timeout, with a limit of 1 second in place of the script's.
    (tmp_path / "bin").mkdir()
    stand_in = tmp_path / "bin" / "timeout"
    stand_in.write_text(
        f'#!/usr/bin/env bash\nexec {shutil.which("timeout")} "$1" 1 "${{@:3}}"\n'
    )
    stand_in.chmod(0o755)
    silent_ssh = tmp_path / "silent-ssh"
    silent_ssh.write_text("#!/usr/bin/env bash\nsleep 300\n")
    silent_ssh.chmod(0o755)

    ended = run_sfe(
        tmp_path,
        "--checkout",
        str(checkout),
        REPO,
        "1",
        GIT_SSH=str(silent_ssh),
        GIT_SSH_VARIANT="ssh",
    )

    # FR-698-3.
    assert ended.returncode == 0, ended.stderr
    assert ended.docker_args is not None
    # FR-698-1: nothing shows that the work is on GitHub.
    assert worktree.exists()
    assert has_branch(checkout)
    # FR-698-2.
    assert "didn't answer" in lines_about_the_branch(ended)


def test_cleans_up_when_the_checkout_is_the_writers_worktree(
    tmp_path: Path, checkout: Path
) -> None:
    worktree = add_worktree(checkout)

    start(tmp_path, worktree)

    # FR-698-1.
    assert not worktree.exists()
    assert not has_branch(checkout)
