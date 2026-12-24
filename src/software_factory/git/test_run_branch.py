import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.run_branch import (
    MergeFailedError,
    clone_run_branch,
    fetch,
    merge,
)
from software_factory.git.working_copy import Remote, WorkingCopy

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.git.command import CommitId

RUN_BRANCH = "factory/issue-7"


def push_to_run_branch(author: Path, name: str, text: str) -> CommitId:
    run_git("switch", "--quiet", "--force-create", RUN_BRANCH, cwd=author)
    commit = commit_file(author, name, text)
    run_git("push", "--quiet", "origin", RUN_BRANCH, cwd=author)
    return commit


def test_merge_the_implementer_left_unfinished_is_kept(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    start = push_to_run_branch(author, "TILES.md", "Tiles\n")
    copy = WorkingCopy(
        tmp_path / "copies" / "working-copy",
        Remote(str(remote)),
        RUN_BRANCH,
        start,
        FAKE_ROLE_USERS.implementer,
    )
    asyncio.run(clone_run_branch(copy))
    run_git("switch", "--quiet", "--create", "side", cwd=copy.path)
    commit_file(copy.path, "SIDE.md", "Side\n")
    run_git("switch", "--quiet", RUN_BRANCH, cwd=copy.path)
    run_git("merge", "--quiet", "--no-ff", "--no-commit", "side", cwd=copy.path)
    push_to_run_branch(author, "OWNER.md", "The owner\n")

    async def bring_up_to_date() -> None:
        await merge(copy, (await fetch(copy)).run_branch)

    with pytest.raises(MergeFailedError):
        asyncio.run(bring_up_to_date())

    # Bug: bringing the copy up to date undid a merge that wasn't finished, and its
    # changes were lost.
    assert (copy.path / "SIDE.md").read_text() == "Side\n"
    assert (copy.path / ".git" / "MERGE_HEAD").exists()


def test_merge_goes_on_past_a_staged_change_to_another_file(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    start = push_to_run_branch(author, "TILES.md", "Tiles\n")
    copy = WorkingCopy(
        tmp_path / "copies" / "working-copy",
        Remote(str(remote)),
        RUN_BRANCH,
        start,
        FAKE_ROLE_USERS.implementer,
    )
    asyncio.run(clone_run_branch(copy))
    commit_file(copy.path, "ANSWER.md", "7 tiles\n")
    (copy.path / "NEW.md").write_text("Half done\n")
    run_git("add", "NEW.md", cwd=copy.path)
    push_to_run_branch(author, "OWNER.md", "The owner\n")

    async def bring_up_to_date() -> None:
        await merge(copy, (await fetch(copy)).run_branch)

    asyncio.run(bring_up_to_date())

    # TR-744-3.
    assert (copy.path / "OWNER.md").exists()
    assert (copy.path / "NEW.md").read_text() == "Half done\n"

    push_to_run_branch(author, "ANSWER.md", "6 tiles\n")
    run_git("add", "NEW.md", cwd=copy.path)
    with pytest.raises(MergeFailedError):
        asyncio.run(bring_up_to_date())

    # Bug: a merge that failed left the copy with nothing staged.
    assert run_git("diff", "--cached", "--name-only", cwd=copy.path) == "NEW.md"


def test_default_branch_is_found_when_another_branch_has_the_same_commit(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    run_git("push", "--quiet", "origin", "main:refs/heads/a-copy-of-main", cwd=author)
    start = push_to_run_branch(author, "TILES.md", "Tiles\n")
    copy = WorkingCopy(
        tmp_path / "copies" / "working-copy",
        Remote(str(remote)),
        RUN_BRANCH,
        start,
        FAKE_ROLE_USERS.implementer,
    )
    held = asyncio.run(clone_run_branch(copy)).default_branch
    run_git("switch", "--quiet", "main", cwd=author)
    newer = commit_file(author, "BOARD.md", "The board\n")
    run_git("push", "--quiet", "origin", "main", cwd=author)

    found = asyncio.run(fetch(copy))

    # Bug: a fetch took another branch at the same commit for the default branch.
    assert found.default_held == held
    assert found.default_branch == newer
