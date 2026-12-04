import asyncio
import shutil
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.git.command import git
from software_factory.git.working_copy import clone_as
from software_factory.role_users import remove_as, run_as, share_folder, share_tree

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterable, Mapping

    from software_factory.git.working_copy import Remote
    from software_factory.loop.acceptance import AcceptanceTests
    from software_factory.role_users import RoleUser


@asynccontextmanager
async def plan_review_copy(
    remote: Remote, tests: AcceptanceTests | None, user: RoleUser
) -> AsyncIterator[Path]:
    """A new folder that holds the plan reviewer's copy, removed when the block ends.

    The copy is a clone of the remote's default branch, with its git history, and the
    acceptance test files of `tests` added and not yet committed (TR-56). It belongs to
    the plan reviewer's user `user` (TD-32). It has no environment, since the plan
    reviewer doesn't run the project's code.
    """
    folder = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix="plan-review-"))
    path = folder / "copy"
    try:
        # The plan reviewer's user makes its copy in this folder.
        await asyncio.to_thread(share_folder, folder, user, 0o770)
        await clone_as(remote, path, user)
        if tests is not None:
            # Literal, since git would otherwise read a path such as `test_[ab].py` as
            # a pattern.
            await git(
                *("--literal-pathspecs", "checkout", tests.tip, "--", *tests.files),
                cwd=path,
                user=user,
            )
        yield path
    finally:
        await remove_as(user, path)
        await asyncio.to_thread(shutil.rmtree, folder)


async def write_planner_tests(
    path: Path, user: RoleUser, texts: Mapping[str, str], dropped: Iterable[str]
) -> None:
    """Writes the planner's acceptance test files into the plan reviewer's copy at
    `path`, not committed, and deletes each file in `dropped` (TR-56).

    `texts` holds each file's text by its path from the repo's root. `dropped` holds
    the files the plan no longer has.
    """
    for file in dropped:
        await run_as(user, "rm", "--force", "--", str(path / file))
    # The plan reviewer's user writes them, since only it can write in its copy. It
    # copies them from a folder the workflow shares with its group.
    with tempfile.TemporaryDirectory(prefix="planner-tests-") as staging_folder:
        staging = Path(staging_folder)
        for number, text in enumerate(texts.values()):
            await asyncio.to_thread(
                (staging / str(number)).write_text, text, encoding="utf-8"
            )
        await asyncio.to_thread(share_tree, staging, user)
        for number, file in enumerate(texts):
            await run_as(
                user,
                *("install", "-D", "--mode=644", "--"),
                *(str(staging / str(number)), str(path / file)),
            )
