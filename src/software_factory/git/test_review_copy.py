import asyncio
import grp
import os
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.command import git
from software_factory.git.review_copy import review_copy, review_diff
from software_factory.git.working_copy import (
    Remote,
    WorkingCopy,
    commit,
    run_branch_name,
    working_copy,
)

STARTED = datetime(2026, 11, 24, 21, 30, 0, tzinfo=UTC)
REVIEWER = FAKE_ROLE_USERS.quality_reviewer

if TYPE_CHECKING:
    from contextlib import AbstractAsyncContextManager
    from pathlib import Path

    from software_factory.git.command import CommitId


def started(remote: Path, tmp_path: Path) -> AbstractAsyncContextManager[WorkingCopy]:
    return working_copy(
        Remote(str(remote)),
        run_branch_name(7, STARTED),
        tmp_path / "work",
        FAKE_ROLE_USERS.implementer,
    )


def work(path: Path, files: dict[str, str | None]) -> None:
    """Writes each file, or deletes it where its text is None."""
    for name, text in files.items():
        if text is None:
            (path / name).unlink()
        else:
            (path / name).write_text(text)


async def committed(copy: WorkingCopy, files: dict[str, str | None]) -> CommitId:
    work(copy.path, files)
    commit_id = await commit(copy, f"Change {', '.join(files)}")
    assert commit_id is not None
    return commit_id


def test_review_copy_holds_the_review_diff_as_changes_not_yet_committed(
    remote: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with started(remote, tmp_path) as copy:
            await committed(copy, {"TILES.md": "Tiles\n", "RULES.md": "Rules\n"})
            first = await review_diff(copy, copy.start)
            await committed(
                copy,
                {"TILES.md": "Fixed tiles\n", "RULES.md": None, "LAWS.md": "Laws\n"},
            )
            second = await review_diff(copy, first.end)
            (copy.path / "NOTES.md").write_text("Staged\n")
            await git("add", "NOTES.md", cwd=copy.path)
            async with review_copy(copy.path, second, REVIEWER) as path:
                # TD-28, TD-29.
                await check_review_copy(path)
            assert not path.exists()
            assert await git("status", "--porcelain", cwd=copy.path) == "A  NOTES.md"

    asyncio.run(run())


async def check_review_copy(path: Path) -> None:
    log = await git("log", "--format=%an %s", cwd=path)
    assert log == "Software factory base"
    base_files = await git("ls-tree", "-r", "--name-only", "HEAD", cwd=path)
    assert base_files.splitlines() == ["README.md", "RULES.md", "TILES.md"]
    changes = await git("diff", "HEAD", "--name-status", cwd=path)
    assert changes.splitlines() == ["A\tLAWS.md", "D\tRULES.md", "M\tTILES.md"]
    assert (path / "TILES.md").read_text() == "Fixed tiles\n"


def test_later_rounds_review_copy_shows_the_runs_earlier_work(
    remote: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with started(remote, tmp_path) as copy:
            await committed(copy, {"TILES.md": "Tiles\n", "RULES.md": "Rules\n"})
            first = await review_diff(copy, copy.start)
            await committed(copy, {"TILES.md": "Fixed tiles\n", "RULES.md": None})
            second = await review_diff(copy, first.end, copy.start)
            async with review_copy(copy.path, second, REVIEWER) as path:
                log = await git("log", "--format=%an: %s", cwd=path)
                earlier = await git("diff", "HEAD~1", "HEAD", "--name-status", cwd=path)
                changes = await git("diff", "HEAD", "--name-status", cwd=path)
            # TD-28: two commits of the factory's own, with none of the implementer's
            # commit messages.
            assert log.splitlines() == [
                "Software factory: base",
                "Software factory: before the run's earlier work",
            ]
            # TD-28: the run's earlier work is the diff between the two commits.
            assert earlier.splitlines() == ["A\tRULES.md", "A\tTILES.md"]
            # TD-29.
            assert changes.splitlines() == ["D\tRULES.md", "M\tTILES.md"]

    asyncio.run(run())


def test_review_copy_belongs_to_the_reviewers_group_which_can_write_it(
    remote: Path, tmp_path: Path
) -> None:
    async def run() -> list[os.stat_result]:
        async with started(remote, tmp_path) as copy:
            await committed(copy, {"TILES.md": "Tiles\n"})
            diff = await review_diff(copy, copy.start)
            async with review_copy(copy.path, diff, REVIEWER) as path:
                entries = [path, *path.rglob("*")]
                return [entry.lstat() for entry in entries]

    folder, *entries = asyncio.run(run())

    # TD-32: the review copy is the workflow's user's, the reviewer's group can write
    # it, and other users can't reach it.
    reviewer_group = grp.getgrnam(REVIEWER.group).gr_gid
    assert folder.st_uid == os.getuid()
    assert folder.st_mode & 0o007 == 0
    for entry in (folder, *entries):
        assert entry.st_gid == reviewer_group
        assert entry.st_mode & 0o060 == 0o060


def test_review_copy_is_removed_with_a_folder_made_read_only(
    remote: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with started(remote, tmp_path) as copy:
            await committed(copy, {"TILES.md": "Tiles\n"})
            async with review_copy(
                copy.path, await review_diff(copy, copy.start), REVIEWER
            ) as path:
                locked = path / ".cache"
                locked.mkdir()
                (locked / "module.txt").write_text("Cached\n")
                locked.chmod(0o555)
            # Bug: a read-only folder in the review copy ended the run with an error.
            assert not path.exists()

    asyncio.run(run())


def test_review_copy_holds_files_marked_export_ignore(
    remote: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with started(remote, tmp_path) as copy:
            files: dict[str, str | None] = {
                ".gitattributes": "TILES.md export-ignore\n",
                "TILES.md": "Tiles\n",
            }
            await committed(copy, files)
            diff = await review_diff(copy, copy.start)
            async with review_copy(copy.path, diff, REVIEWER) as path:
                # TD-28.
                assert (path / "TILES.md").read_text() == "Tiles\n"

    asyncio.run(run())


def test_review_copy_holds_tracked_files_the_project_ignores(
    remote: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with started(remote, tmp_path) as copy:
            work(copy.path, {".gitignore": "*.env\n", "example.env": "A=1\n"})
            await git("add", "--force", "example.env", cwd=copy.path)
            await commit(copy, "Add an example env file")
            first = await review_diff(copy, copy.start)
            await committed(copy, {"example.env": "A=2\n"})
            second = await review_diff(copy, first.end)
            async with review_copy(copy.path, second, REVIEWER) as path:
                changes = await git("diff", "HEAD", "--name-status", cwd=path)
                # TD-29.
                assert changes == "M\texample.env"

    asyncio.run(run())


def test_base_commit_skips_the_machines_signing_and_hooks(
    remote: Path, tmp_path: Path
) -> None:
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    for hook in ("pre-commit", "prepare-commit-msg", "post-commit"):
        (hooks / hook).write_text("#!/bin/sh\nexit 1\n")
        (hooks / hook).chmod(0o755)

    async def run() -> None:
        async with started(remote, tmp_path) as copy:
            await committed(copy, {"TILES.md": "Tiles\n"})
            diff = await review_diff(copy, copy.start)
            for setting in ("commit.gpgsign=true", "gpg.program=false"):
                await git("config", "--global", *setting.split("="), cwd=copy.path)
            await git("config", "--global", "core.hooksPath", str(hooks), cwd=copy.path)
            async with review_copy(copy.path, diff, REVIEWER) as path:
                # TD-28.
                assert await git("log", "--format=%s", cwd=path) == "base"

    asyncio.run(run())
