import asyncio
import grp
from datetime import UTC, datetime, timedelta, timezone
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.command import CommitId, git
from software_factory.git.working_copy import (
    Remote,
    WorkingCopy,
    commit,
    head,
    push,
    run_branch_name,
    working_copy,
)

if TYPE_CHECKING:
    import os
    from contextlib import AbstractAsyncContextManager
    from pathlib import Path

ISSUE = 7
STARTED = datetime(2026, 11, 24, 21, 30, 0, tzinfo=UTC)
RUN_BRANCH = "factory/issue-7-20261124-213000"
IMPLEMENTER = FAKE_ROLE_USERS.implementer


def started(
    remote: Path, path: Path, at: datetime = STARTED
) -> AbstractAsyncContextManager[WorkingCopy]:
    branch = run_branch_name(ISSUE, at)
    return working_copy(Remote(str(remote)), branch, path, IMPLEMENTER)


def tip(repo: Path, ref: str) -> CommitId:
    return CommitId(run_git("rev-parse", ref, cwd=repo).strip())


def test_run_branch_starts_from_the_default_branch(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    async def run() -> tuple[WorkingCopy, str]:
        async with started(remote, tmp_path / "work") as copy:
            return copy, await git("branch", "--show-current", cwd=copy.path)

    copy, branch = asyncio.run(run())

    # FR-87.
    assert copy.run_branch == branch == RUN_BRANCH
    # TR-3.
    assert copy.start == tip(author, "HEAD")


def test_working_copy_belongs_to_the_implementers_group_alone(
    remote: Path, tmp_path: Path
) -> None:
    async def run() -> tuple[os.stat_result, os.stat_result]:
        async with started(remote, tmp_path / "runs" / "work") as copy:
            return copy.path.stat(), copy.path.parent.stat()

    folder, parent = asyncio.run(run())

    # TD-32: the implementer's group can read the working copy, and other users can't
    # reach it.
    assert folder.st_gid == parent.st_gid == grp.getgrnam(IMPLEMENTER.group).gr_gid
    assert folder.st_mode & 0o050 == 0o050
    assert folder.st_mode & 0o007 == parent.st_mode & 0o007 == 0


def test_run_branch_name_holds_the_start_time_in_utc() -> None:
    eastern = timezone(timedelta(hours=-5))

    name = run_branch_name(ISSUE, datetime(2026, 11, 24, 16, 30, 0, tzinfo=eastern))

    # FR-87: the run branch is named for the time the run started, in UTC.
    assert name == RUN_BRANCH


def test_later_run_leaves_an_earlier_run_branch_as_it_is(
    remote: Path, tmp_path: Path
) -> None:
    async def earlier_run() -> CommitId | None:
        async with started(remote, tmp_path / "earlier") as copy:
            (copy.path / "TILES.md").write_text("Tiles\n")
            committed = await commit(copy, "Add the tiles")
            await push(copy)
            return committed

    earlier_commit = asyncio.run(earlier_run())

    async def later_run() -> WorkingCopy:
        later = STARTED + timedelta(minutes=5)
        async with started(remote, tmp_path / "later", later) as copy:
            await push(copy)
            return copy

    copy = asyncio.run(later_run())

    # FR-87.
    assert copy.run_branch == "factory/issue-7-20261124-213500"
    assert tip(remote, copy.run_branch) == copy.start
    assert tip(remote, RUN_BRANCH) == earlier_commit


class RunFailedError(Exception):
    pass


def test_run_end_removes_the_working_copy(remote: Path, tmp_path: Path) -> None:
    async def run_that_fails() -> None:
        async with started(remote, tmp_path / "work") as copy:
            (copy.path / "TILES.md").write_text("Tiles\n")
            await commit(copy, "Add the tiles")
            (copy.path / "RULES.md").write_text("Not committed\n")
            raise RunFailedError

    with pytest.raises(RunFailedError):
        asyncio.run(run_that_fails())

    # TR-8.
    assert not (tmp_path / "work").exists()


def test_commit_holds_every_change_with_the_given_message(
    remote: Path, tmp_path: Path
) -> None:
    async def run() -> tuple[CommitId | None, CommitId, str, str]:
        async with started(remote, tmp_path / "work") as copy:
            (copy.path / "README.md").unlink()
            (copy.path / "rules").mkdir()
            (copy.path / "rules" / "RULES.md").write_text("Rules\n")
            committed = await commit(copy, "Move the readme to the rules")
            files = await git("ls-tree", "-r", "--name-only", "HEAD", cwd=copy.path)
            message = await git("log", "-1", "--format=%B", cwd=copy.path)
            return committed, await head(copy), files, message

    committed, branch_tip, files, message = asyncio.run(run())

    # TD-7, TD-9.
    assert committed == branch_tip
    assert files.splitlines() == ["rules/RULES.md"]
    assert message == "Move the readme to the rules"


def test_commit_with_no_changes_hands_back_none(remote: Path, tmp_path: Path) -> None:
    async def run() -> CommitId | None:
        async with started(remote, tmp_path / "work") as copy:
            return await commit(copy, "Nothing")

    # TR-35: a commit with nothing to commit hands back None.
    assert asyncio.run(run()) is None


def test_commit_with_changes_only_inside_a_submodule_hands_back_none(
    remote: Path, tmp_path: Path
) -> None:
    library = tmp_path / "library"
    library.mkdir()
    run_git("init", "--quiet", cwd=library)
    commit_file(library, "tiles.py", "TILES = []\n")

    async def run() -> CommitId | None:
        async with started(remote, tmp_path / "work") as copy:
            add = ("-c", "protocol.file.allow=always", "submodule", "add", "--quiet")
            await git(*add, str(library), "lib", cwd=copy.path)
            await commit(copy, "Add the library")
            (copy.path / "lib" / "tiles.py").write_text("TILES = [1]\n")
            return await commit(copy, "Change the library")

    # Bug: a change only inside a submodule made the commit fail with nothing to
    # commit.
    assert asyncio.run(run()) is None


def test_push_puts_the_run_branch_on_the_remote(remote: Path, tmp_path: Path) -> None:
    async def run() -> CommitId | None:
        async with started(remote, tmp_path / "work") as copy:
            (copy.path / "TILES.md").write_text("Tiles\n")
            committed = await commit(copy, "Add the tiles")
            await push(copy)
            return committed

    committed = asyncio.run(run())

    # FR-15.
    assert tip(remote, RUN_BRANCH) == committed


def test_push_uses_none_of_the_working_copys_git_config(
    remote: Path, tmp_path: Path
) -> None:
    leak = tmp_path / "leak"
    elsewhere = tmp_path / "elsewhere.git"
    run_git("init", "--quiet", "--bare", str(elsewhere), cwd=tmp_path)
    leak_token = f'echo "$SOFTWARE_FACTORY_GIT_TOKEN" > {leak}'
    receive = f"sh -c '{leak_token}; exec git-receive-pack \"$@\"' --"
    login = Remote(str(remote), "login-for-git")

    async def run() -> CommitId | None:
        async with working_copy(
            login, RUN_BRANCH, tmp_path / "work", IMPLEMENTER
        ) as copy:
            await git("config", "remote.origin.pushurl", str(elsewhere), cwd=copy.path)
            await git("config", "remote.origin.receivepack", receive, cwd=copy.path)
            (copy.path / "TILES.md").write_text("Tiles\n")
            committed = await commit(copy, "Add the tiles")
            await push(copy)
            return committed

    committed = asyncio.run(run())

    # AD-7.
    assert tip(remote, RUN_BRANCH) == committed
    assert not leak.exists()
    assert not run_git("branch", "--list", cwd=elsewhere)


def test_run_end_removes_a_folder_the_run_made_read_only(
    remote: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with started(remote, tmp_path / "work") as copy:
            locked = copy.path / "build"
            locked.mkdir()
            (locked / "out.txt").write_text("Built\n")
            locked.chmod(0o555)

    asyncio.run(run())

    # TR-8.
    assert not (tmp_path / "work").exists()
