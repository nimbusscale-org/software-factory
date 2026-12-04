import asyncio
import grp
from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.command import CommitId, git
from software_factory.git.working_copy import Remote
from software_factory.loop.acceptance import AcceptanceTests
from software_factory.loop.conftest import (
    ACCEPTANCE_BRANCH,
    push_acceptance_branch,
    push_files,
)
from software_factory.loop.plan_review_copy import plan_review_copy

if TYPE_CHECKING:
    import os
    from pathlib import Path

PLAN_REVIEWER = FAKE_ROLE_USERS.plan_reviewer
ACCEPTANCE_TEST_FILE = "tests/test_tiles_shown.sh"


def acceptance_tests(author: Path) -> AcceptanceTests:
    """Puts an acceptance test file on the issue's acceptance branch."""
    push_acceptance_branch(author, {ACCEPTANCE_TEST_FILE: "exit 1\n"})
    tip = run_git("rev-parse", ACCEPTANCE_BRANCH, cwd=author)
    return AcceptanceTests(ACCEPTANCE_BRANCH, CommitId(tip), (ACCEPTANCE_TEST_FILE,))


def test_plan_review_copy_holds_the_default_branch_its_history_and_the_tests(
    remote: Path, author: Path
) -> None:
    push_files(author, {"TILES.md": "Tiles\n"})
    tests = acceptance_tests(author)

    async def run() -> tuple[str, str, str, str]:
        async with plan_review_copy(Remote(str(remote)), tests, PLAN_REVIEWER) as path:
            log = await git("log", "--format=%s", cwd=path)
            files = await git("ls-tree", "-r", "--name-only", "HEAD", cwd=path)
            status = await git("status", "--porcelain", cwd=path)
            branch_log = await git(
                "log", "--format=%s", f"origin/{ACCEPTANCE_BRANCH}", cwd=path
            )
            return log, files, status, branch_log

    log, files, status, branch_log = asyncio.run(run())

    # TR-56: the default branch, with its git history.
    assert log == run_git("log", "--format=%s", "main", cwd=author)
    assert len(log.splitlines()) > 1
    assert "TILES.md" in files.splitlines()
    assert ACCEPTANCE_TEST_FILE not in files.splitlines()
    # TR-56: the acceptance test files, added and not yet committed.
    assert status == f"A  {ACCEPTANCE_TEST_FILE}"
    # TR-56: the issue's acceptance branch.
    assert branch_log.splitlines()[0] == f"Change {ACCEPTANCE_BRANCH}"


def test_plan_review_copy_with_no_acceptance_tests_has_no_changes(
    remote: Path,
) -> None:
    async def run() -> str:
        async with plan_review_copy(Remote(str(remote)), None, PLAN_REVIEWER) as path:
            return await git("status", "--porcelain", cwd=path)

    # TR-56: only the default branch, when the issue has no acceptance branch.
    assert asyncio.run(run()) == ""


def test_plan_review_copy_belongs_to_the_plan_reviewers_group_alone(
    remote: Path,
) -> None:
    async def run() -> tuple[os.stat_result, os.stat_result]:
        async with plan_review_copy(Remote(str(remote)), None, PLAN_REVIEWER) as path:
            return path.stat(), path.parent.stat()

    folder, parent = asyncio.run(run())

    # TD-32: the plan reviewer's group can read its copy, and other users can't reach
    # it.
    assert folder.st_gid == parent.st_gid == grp.getgrnam(PLAN_REVIEWER.group).gr_gid
    assert folder.st_mode & 0o050 == 0o050
    assert folder.st_mode & 0o007 == parent.st_mode & 0o007 == 0
