import asyncio
import contextlib
import os
import shutil
import tempfile
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId, git
from software_factory.git.working_copy import WorkingCopy, head, remove
from software_factory.role_users import RoleCommandError, remove_as, share_tree

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Collection, Mapping

    from software_factory.role_users import RoleUser

# The review copy's commit is only there to show the review diff (TD-28). So it has a
# fixed author, and turns off signing and every hook, which have nothing to check here.
# It then works on a machine with no git identity or signing key, and the machine's git
# identity stays out of the review copy (TR-21). The author is set through these
# variables, not git config. Git sets them for the hooks it runs, and they win over
# config, so code run from a hook would otherwise commit as the hook's author.
BASE_COMMIT_AUTHOR = {
    "GIT_AUTHOR_NAME": "Software factory",
    "GIT_AUTHOR_EMAIL": "factory@localhost",
    "GIT_COMMITTER_NAME": "Software factory",
    "GIT_COMMITTER_EMAIL": "factory@localhost",
}
BASE_COMMIT = (
    *("-c", "commit.gpgsign=false", "-c", f"core.hooksPath={os.devnull}"),
    *("commit", "--quiet", "--allow-empty", "--message", "base"),
)


# --force, since a project can track a file that its .gitignore matches, and a plain
# add leaves such a file out. Every file in the review copy is one the project tracks.
ADD_EVERY_FILE = ("add", "--all", "--force")


@dataclass(frozen=True)
class ReviewDiff:
    start: CommitId
    end: CommitId


async def review_diff(working_copy: WorkingCopy, start: CommitId) -> ReviewDiff:
    """The review diff from `start` to the working copy's last commit."""
    return ReviewDiff(start, await head(working_copy))


async def same_files(repo: Path, diff: ReviewDiff) -> bool:
    """Whether the diff's start and end hold the same files, so the diff is empty.

    `repo` is a repo that holds both commits.
    """
    trees = await git(
        "rev-parse", f"{diff.start}^{{tree}}", f"{diff.end}^{{tree}}", cwd=repo
    )
    start_tree, end_tree = trees.split()
    return start_tree == end_tree


@asynccontextmanager
async def review_copy(
    repo: Path, diff: ReviewDiff, user: RoleUser, folder: Path | None = None
) -> AsyncIterator[Path]:
    """A new folder that holds the review copy (TD-28, TD-29).

    `repo` is a repo of the workflow's own that holds each of the diff's commits. The
    review copy belongs to the workflow's user, and the reviewer's user `user` reads
    and writes it through its group.

    `folder` is the run's folder for the copy's job, which holds the copy at `user`'s
    name, or None for a temporary folder. A copy in a run's folder that was made in full
    is kept when the block ends, so a job that didn't finish keeps its copy (TR-524-2),
    and `remove_job_copy` removes it. A copy whose making failed, and a temporary
    folder, are removed whenever the block ends. What a job that didn't finish left at
    the copy's path is removed first, since it can be half made.
    """
    if folder is None:
        path = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix="review-copy-"))
    else:
        path = folder / user.name
        await remove_left(path, user)
        await asyncio.to_thread(make_copy_folder, path)
    shared = False
    try:
        await git("init", "--quiet", cwd=path)
        await commit_files(repo, diff.start, path)
        await write_files(repo, diff.end, path)
        # Staged, so `git diff HEAD` shows the files the review diff adds. Left
        # unstaged, they'd be untracked, and missing from it.
        await git(*ADD_EVERY_FILE, cwd=path)
        await asyncio.to_thread(share_tree, path, user)
        shared = True
        yield path
    finally:
        # The role's user empties it, since the project setup or the role's commands
        # leave files of that user's in it.
        if not shared:
            await asyncio.to_thread(remove, path)
        elif folder is None:
            await remove_as(user, path)


@asynccontextmanager
async def left_review_copy(folder: Path, user: RoleUser) -> AsyncIterator[Path]:
    """The copy at `user`'s name in the run's folder `folder` for the copy's job, as it
    is. It's kept when the block ends, as `review_copy` keeps a copy in a run's
    folder."""
    yield folder / user.name


async def remove_job_copy(folder: Path | None, user: RoleUser) -> None:
    """Removes the copy at `user`'s name in the run's folder `folder` for the copy's
    job, as the copy's role user. Does nothing when `folder` is None."""
    if folder is not None:
        await remove_as(user, folder / user.name)


async def remove_left(path: Path, user: RoleUser) -> None:
    """Removes the copy at `path`, if there's one, as the copy's role user `user`, and
    then as the workflow's user."""
    # The role's user can't open a folder that never got the role's group, such as in
    # a copy whose making stopped partway, and the workflow's user can't remove the
    # role's files. Each removes what it can.
    with contextlib.suppress(RoleCommandError):
        await remove_as(user, path)
    await asyncio.to_thread(remove, path)


def make_copy_folder(path: Path) -> None:
    """Makes the folder at `path`, which only the workflow's user can open, in a folder
    whose names other users can't list."""
    # chmod, since mkdir's mode is masked by the umask.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o711)
    path.mkdir()
    path.chmod(0o700)


async def commit_files(repo: Path, commit: CommitId, path: Path) -> None:
    """Commits the files as they stood at `commit` in the review copy at `path`, as
    the factory, then empties it for the next files."""
    await write_files(repo, commit, path)
    await git(*ADD_EVERY_FILE, cwd=path)
    await git(*BASE_COMMIT, cwd=path, extra_env=BASE_COMMIT_AUTHOR)
    await asyncio.to_thread(clear, path)


async def write_files(repo: Path, commit: CommitId, path: Path) -> None:
    """Writes the files as they stood at `commit` into `path`, with no git history."""
    # Not git archive, which leaves out the files a project marks export-ignore. A
    # separate index, so `repo`'s own index stays as it is.
    with tempfile.TemporaryDirectory() as index_folder:
        index = {"GIT_INDEX_FILE": str(Path(index_folder) / "index")}
        await git("read-tree", commit, cwd=repo, extra_env=index)
        await git(
            *("checkout-index", "--all", f"--prefix={path}{os.sep}"),
            cwd=repo,
            extra_env=index,
        )


async def commit_with(
    repo: Path,
    commit: CommitId,
    files: Mapping[str, CommitId],
    deleted: Collection[str],
) -> CommitId:
    """A commit in `repo`, which belongs to the workflow, that holds the files of
    `commit`, with each of `files` as the commit it names has it, and without
    `deleted`."""
    if not files and not deleted:
        return commit
    with tempfile.TemporaryDirectory() as index_folder:
        index = {"GIT_INDEX_FILE": str(Path(index_folder) / "index")}
        await git("read-tree", commit, cwd=repo, extra_env=index)
        for path in deleted:
            await git(
                *("update-index", "--force-remove", "--", path),
                cwd=repo,
                extra_env=index,
            )
        for path, source in files.items():
            entry = await git("ls-tree", source, "--", path, cwd=repo)
            # The entry is the mode, the type and the object, then a tab and the path.
            mode, _, blob = entry.split("\t", 1)[0].split()
            await git(
                *("update-index", "--add", "--replace"),
                *("--cacheinfo", f"{mode},{blob},{path}"),
                cwd=repo,
                extra_env=index,
            )
        tree = await git("write-tree", cwd=repo, extra_env=index)
    return CommitId(
        await git(
            *("commit-tree", tree, "-m", "base"),
            cwd=repo,
            extra_env=BASE_COMMIT_AUTHOR,
        )
    )


def clear(path: Path) -> None:
    """Deletes everything in `path` but the review copy's own git folder."""
    for child in path.iterdir():
        if child.name == ".git":
            continue
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
