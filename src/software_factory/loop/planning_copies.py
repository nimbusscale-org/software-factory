"""The planner's copy and the plan reviewer's copy of the PR's head branch, the repo
the doc reviewer's review copy is made from, and the push of the planner's changes.

Each copy belongs to its role's user (TD-32), and every git command in it runs as that
user (TD-33). Neither copy gets the project setup, since TR-406-1 and TR-406-2 give
neither role a way to run the project's code.
"""

import asyncio
import shutil
import tempfile
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId, git
from software_factory.git.review_copy import BASE_COMMIT_AUTHOR, ReviewDiff
from software_factory.git.working_copy import bundle_from, commit_as
from software_factory.role_users import remove_as, run_as, share_folder, share_tree

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from software_factory.git.working_copy import Remote
    from software_factory.role_users import RoleUser


@dataclass(frozen=True)
class RoleCopy:
    path: Path
    # The role's user, which owns the copy.
    user: RoleUser


async def fork_point(clone: Path, base_branch: str, head_branch: str) -> CommitId:
    """The commit where the head branch branched off the base branch, in the bare clone
    at `clone`."""
    return CommitId(
        await git(
            *("merge-base", f"refs/heads/{base_branch}", f"refs/heads/{head_branch}"),
            cwd=clone,
        )
    )


@asynccontextmanager
async def branch_copy(
    clone: Path, branch: str, path: Path, user: RoleUser
) -> AsyncIterator[RoleCopy]:
    """Clones `branch` of the bare clone at `clone` at `path`, with its history, and
    removes it at the end.

    The copy holds no other branch, since TR-406-1 and TR-406-2 give each role only the
    head branch. It belongs to `user` and its group. Its parent folder gets that group
    too, so it can't be the folder of another role's copy.
    """
    try:
        await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(share_folder, path.parent, user, 0o770)
        await run_as(user, "mkdir", "--mode=750", "--", str(path))
        async with bundle_from(clone, user, (f"refs/heads/{branch}",)) as bundle:
            # The branch is named, since a bundle of named refs holds no HEAD.
            await git(
                *("clone", "--quiet", "--branch", branch, "--"),
                *(str(bundle), str(path)),
                cwd=path,
                user=user,
            )
        yield RoleCopy(path, user)
    finally:
        await remove_as(user, path)


@asynccontextmanager
async def plan_review_copy(
    clone: Path, branch: str, user: RoleUser
) -> AsyncIterator[RoleCopy]:
    """The plan reviewer's copy of `branch`, in a new folder that's removed at the
    end."""
    folder = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix="plan-review-"))
    try:
        async with branch_copy(clone, branch, folder / "copy", user) as copy:
            yield copy
    finally:
        await asyncio.to_thread(shutil.rmtree, folder)


async def with_planner_changes(
    planner: RoleCopy, reviewer: RoleCopy, start: CommitId
) -> str:
    """Puts the plan reviewer's copy back to its branch's last commit, writes the
    planner's changes into it, not committed, and hands back the diff from `start`.

    The changes stay uncommitted, so `git show` in the plan reviewer's copy gives each
    file as the head branch holds it before them (FR-406-5).
    """
    await git("reset", "--quiet", "--hard", cwd=reviewer.path, user=reviewer.user)
    await git(
        "clean", "-d", "--force", "--quiet", cwd=reviewer.path, user=reviewer.user
    )
    changed, deleted = await planner_changes(planner)
    for file in deleted:
        await run_as(reviewer.user, "rm", "--force", "--", str(reviewer.path / file))
    await write_files(planner, reviewer, changed)
    # Staged, so the diff below holds the files the planner added too.
    await git("add", "--all", cwd=reviewer.path, user=reviewer.user)
    return await git(
        *("diff", "--cached", "--no-color", "--no-ext-diff", "--no-textconv", start),
        cwd=reviewer.path,
        user=reviewer.user,
    )


async def staged_patch(reviewer: RoleCopy, start: CommitId) -> bytes:
    """The diff from `start` to the files staged in the plan reviewer's copy, as a
    patch that `git apply` takes, binary files too."""
    # Every byte git prints, so the patch keeps the blank line that ends a binary
    # file's patch. Git apply leaves out a binary file whose patch lost it, with no
    # error.
    return await run_as(
        reviewer.user,
        *("git", "-C", str(reviewer.path), "diff", "--cached", "--binary"),
        *("--no-color", "--no-ext-diff", "--no-textconv", start),
    )


@asynccontextmanager
async def doc_review_repo(
    clone: Path, start: CommitId, patch: bytes
) -> AsyncIterator[tuple[Path, ReviewDiff]]:
    """A repo of the workflow's own, which reads the bare clone's commits through
    git's alternates file, with a commit of `patch` applied to `start`. Hands back the
    repo, and the review diff from `start` to that commit (TR-406-3).
    """
    with tempfile.TemporaryDirectory(prefix="doc-review-") as folder_name:
        folder = Path(folder_name)
        repo = folder / "repo"
        await asyncio.to_thread(repo.mkdir)
        await git("init", "--quiet", cwd=repo)
        alternates = repo / ".git" / "objects" / "info" / "alternates"
        await asyncio.to_thread(alternates.write_text, f"{clone / 'objects'}\n")
        await git("read-tree", start, cwd=repo)
        # Git refuses a patch with no change in it.
        if patch.strip():
            patch_file = folder / "changes.patch"
            await asyncio.to_thread(patch_file.write_bytes, patch)
            # The workflow user's config could otherwise refuse the patch for its
            # whitespace.
            await git(
                *("apply", "--cached", "--whitespace=nowarn", str(patch_file)),
                cwd=repo,
            )
        tree = await git("write-tree", cwd=repo)
        # With a fixed author and no signature, so the commit needs no git identity
        # or signing key on the machine.
        end = await git(
            *("commit-tree", "--no-gpg-sign", tree, "-p", start),
            *("-m", "The planner's changes"),
            cwd=repo,
            extra_env=BASE_COMMIT_AUTHOR,
        )
        yield repo, ReviewDiff(start, CommitId(end))


PLANNER_COMMIT_MESSAGE = "Have the planner work on the draft blueprint"


async def push_planner_changes(
    clone: Path, planner: RoleCopy, branch: str, remote: Remote
) -> None:
    """Commits the planner's changes in its copy as its user, brings the commit into
    `branch` of the bare clone at `clone`, and pushes that branch to the remote. Pushes
    nothing when the planner changed nothing.
    """
    if await commit_as(planner.path, planner.user, PLANNER_COMMIT_MESSAGE) is None:
        return
    ref = f"refs/heads/{branch}"
    # Git refuses to fetch from a repo another user owns, so the planner's user hands
    # the commit over in a bundle.
    bundle = await run_as(
        planner.user,
        *("git", "-C", str(planner.path), "bundle", "create", "--quiet", "-", ref),
    )
    with tempfile.TemporaryDirectory(prefix="planner-commit-") as folder:
        bundle_file = Path(folder) / "changes.bundle"
        await asyncio.to_thread(bundle_file.write_bytes, bundle)
        await git("fetch", "--quiet", "--", str(bundle_file), f"{ref}:{ref}", cwd=clone)
    # The workflow pushes from its own clone, since the push needs the GitHub token
    # (AD-7).
    await git("push", "--quiet", "--", remote.url, ref, cwd=clone, token=remote.token)


async def planner_changes(planner: RoleCopy) -> tuple[list[str], list[str]]:
    """The files the planner added or changed, and the files it deleted, as paths from
    the repo's root."""
    # With -z, a path is as it is, not quoted the way git quotes a name that has a
    # space or a letter outside ASCII. With no renames, each entry is one path.
    status = await git(
        *("status", "--porcelain", "-z", "--untracked-files=all", "--no-renames"),
        cwd=planner.path,
        user=planner.user,
    )
    changed: list[str] = []
    deleted: list[str] = []
    for entry in status.split("\0"):
        if not entry:
            continue
        # Two letters for the file's state, a space, then the path.
        state, file = entry[:2], entry[3:]
        (deleted if "D" in state else changed).append(file)
    return changed, deleted


async def write_files(planner: RoleCopy, reviewer: RoleCopy, files: list[str]) -> None:
    """Copies `files` from the planner's copy into the plan reviewer's, each with its
    mode, and a symlink as a symlink, so the diff shows no change the planner didn't
    make.

    `branch_copy` gives other users no access to a copy, so the planner's user archives
    the files, and the plan reviewer's user unpacks them, from a folder the workflow
    shares with its group.
    """
    if not files:
        return
    archive = await run_as(
        planner.user,
        *("tar", "--create", "--file=-", f"--directory={planner.path}", "--"),
        *files,
    )
    with tempfile.TemporaryDirectory(prefix="planner-changes-") as staging_folder:
        staging = Path(staging_folder)
        await asyncio.to_thread((staging / "changes.tar").write_bytes, archive)
        await asyncio.to_thread(share_tree, staging, reviewer.user)
        await run_as(
            reviewer.user,
            *("tar", "--extract", f"--file={staging / 'changes.tar'}"),
            f"--directory={reviewer.path}",
        )
