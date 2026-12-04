import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.command import CommitId, git
from software_factory.git.working_copy import Remote
from software_factory.loop.acceptance import AcceptanceTests, acceptance_branch_name
from software_factory.loop.contract import ContractError
from software_factory.loop.planner_copy import PlannerCopy, planner_copy

if TYPE_CHECKING:
    from pathlib import Path

ISSUE = 7
BRANCH = acceptance_branch_name(ISSUE)
TEST_FILE = "tests/test_tiles.py"
PLANNER = FAKE_ROLE_USERS.planner
BUILDS_THE_ENVIRONMENT = "setup:\n\t@touch built\n\ncheck:\n\t@true\n\ntest:\n"


def push_main(author: Path, makefile: str = BUILDS_THE_ENVIRONMENT) -> CommitId:
    commit_file(author, "Makefile", makefile)
    run_git("push", "--quiet", "origin", "main", cwd=author)
    return CommitId(run_git("rev-parse", "HEAD", cwd=author))


def push_acceptance_branch(author: Path) -> AcceptanceTests:
    run_git("switch", "--quiet", "--create", BRANCH, cwd=author)
    (author / "tests").mkdir()
    tip = commit_file(author, TEST_FILE, "def test_tiles():\n    assert False\n")
    run_git("push", "--quiet", "origin", BRANCH, cwd=author)
    run_git("switch", "--quiet", "main", cwd=author)
    return AcceptanceTests(branch=BRANCH, tip=tip, files=(TEST_FILE,))


async def in_copy(copy: PlannerCopy, *args: str) -> str:
    return await git(*args, cwd=copy.path, user=copy.user)


def test_planner_copy_holds_the_default_branchs_history_and_its_environment(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    last = push_main(author)
    on_remote = run_git("log", "--format=%H", "main", cwd=author)
    run_git("push", "--quiet", "origin", "main:other", cwd=author)

    async def run() -> tuple[PlannerCopy, str, str, bool]:
        path = tmp_path / "planner" / "copy"
        async with planner_copy(Remote(str(remote)), path, PLANNER, None) as copy:
            history = await in_copy(copy, "log", "--format=%H")
            branches = await in_copy(copy, "branch", "--all", "--format=%(refname)")
            return copy, history, branches, (path / "built").exists()

    copy, history, branches, built = asyncio.run(run())

    # TR-55: the default branch with its whole history, and no other branch.
    assert copy.start == copy.base == last
    assert history == on_remote
    assert len(history.split()) > 1
    assert "refs/heads/main" in branches.split()
    assert "other" not in branches
    # TR-55: the environment the project setup builds.
    assert built
    assert copy.acceptance_test_files == ()


def test_planner_copy_holds_the_acceptance_branchs_files(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    last = push_main(author)
    tests = push_acceptance_branch(author)

    async def run() -> tuple[PlannerCopy, str, str, str]:
        path = tmp_path / "planner" / "copy"
        async with planner_copy(Remote(str(remote)), path, PLANNER, tests) as copy:
            branch_tip = await in_copy(
                copy, "rev-parse", f"refs/remotes/origin/{BRANCH}"
            )
            in_base = await in_copy(copy, "show", f"{copy.base}:{TEST_FILE}")
            status = await in_copy(copy, "status", "--porcelain")
            return copy, branch_tip, in_base, status

    copy, branch_tip, in_base, status = asyncio.run(run())

    # TR-55: the issue's acceptance branch, and its files in the copy, committed on
    # top of the default branch.
    assert branch_tip == tests.tip
    assert copy.start == last
    assert copy.base != last
    assert "assert False" in in_base
    assert copy.acceptance_test_files == (TEST_FILE,)
    # TR-55: the issue's acceptance branch's files are in the copy, committed so the
    # planner's `git status` shows no change but what the project setup built.
    assert status.split() == ["??", "built"]


def test_failed_setup_in_planner_copy_aborts_its_job(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_main(author, "setup:\n\t@echo 'No package.json'; exit 1\n\ncheck:\n\ntest:\n")
    path = tmp_path / "planner" / "copy"

    async def run() -> None:
        async with planner_copy(Remote(str(remote)), path, PLANNER, None):
            pass

    with pytest.raises(ContractError) as error:
        asyncio.run(run())

    # TR-57.
    assert "`make setup` failed in the planner's copy" in str(error.value)
    assert "No package.json" in str(error.value)
    assert not path.exists()
