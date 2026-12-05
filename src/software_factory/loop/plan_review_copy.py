import asyncio
import shutil
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.git.command import git
from software_factory.loop.planner_copy import CHANGES_REF, changes_bundle
from software_factory.role_users import remove_as, run_as, share_folder

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from software_factory.loop.planner_copy import PlannerCopy
    from software_factory.role_users import RoleUser


@asynccontextmanager
async def plan_review_copy(user: RoleUser) -> AsyncIterator[Path]:
    """A new folder for the plan reviewer's copy, removed when the block ends.

    The plan reviewer's user `user` makes the copy in it, so the copy belongs to that
    user (TD-32). show_planner_changes fills it.
    """
    folder = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix="plan-review-"))
    path = folder / "copy"
    try:
        await asyncio.to_thread(share_folder, folder, user, 0o770)
        await run_as(user, "mkdir", "--mode=750", "--", str(path))
        yield path
    finally:
        await remove_as(user, path)
        await asyncio.to_thread(shutil.rmtree, folder)


async def show_planner_changes(
    path: Path, user: RoleUser, planner: PlannerCopy
) -> None:
    """Makes the plan reviewer's copy at `path` the PR's head branch, with its git
    history, and the planner's changes at CHANGES_REF not committed (TR-406-2).

    It has no project setup, since the plan reviewer doesn't run the project's code.
    The copy keeps its path from one review to the next, since Claude Code finds a
    session to resume by the folder it ran in.
    """
    async with changes_bundle(planner, user) as bundle:
        if not await asyncio.to_thread((path / ".git").exists):
            # The branch is named, since a bundle of named refs holds no HEAD.
            await git(
                *("clone", "--quiet", "--branch", planner.head_branch, "--"),
                *(str(bundle), str(path)),
                cwd=path,
                user=user,
            )
        await git(
            "fetch", "--quiet", "--", str(bundle), CHANGES_REF, cwd=path, user=user
        )
    # Back to the head branch's files, so a file the planner's earlier changes added,
    # and its later ones deleted, is gone.
    await git("reset", "--hard", "--quiet", cwd=path, user=user)
    await git("clean", "-d", "--force", "--quiet", cwd=path, user=user)
    # --no-overlay deletes each file the planner deleted, too.
    await git(
        "checkout",
        "--no-overlay",
        "--quiet",
        "FETCH_HEAD",
        "--",
        ".",
        cwd=path,
        user=user,
    )
    # Unstaged, so the planner's changes are the copy's changes since its last commit.
    await git("reset", "--quiet", cwd=path, user=user)
