"""The run branch as GitHub has it, in the working copy a continuation goes on in: a
copy made again from it, or a kept one that takes in what it lacks."""

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId, GitError, git
from software_factory.git.working_copy import (
    as_committer,
    bundle_from,
    bundle_of,
    clone_at,
    head,
    in_copy,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

    from software_factory.git.working_copy import WorkingCopy

# Where a fetch keeps the default branch's last commit. The clone's own
# `refs/remotes/origin/HEAD` can name another branch, since a bundle doesn't say which
# branch its HEAD is.
DEFAULT_BRANCH = "refs/software-factory/default-branch"
# The run branch's last commit on GitHub that the copy has taken in.
TAKEN_IN = "refs/software-factory/taken-in"


class MergeFailedError(GitError):
    """The run branch's commits on GitHub couldn't be merged into the working copy. The
    copy is as it was. The message says why."""


@dataclass(frozen=True)
class OnGitHub:
    """Commits of the project's branches on GitHub, as they were at one time."""

    # The run branch's last commit.
    run_branch: CommitId
    # The default branch's last commit, which the run branch can lack.
    default_branch: CommitId
    # The newest commit of the default branch that the run branch holds.
    default_held: CommitId


async def clone_run_branch(copy: WorkingCopy) -> OnGitHub:
    """Clones the remote at the path of `copy`, which no longer has a folder there, on
    the run branch as the remote has it."""
    await clone_at(copy.path, copy.remote, copy.user)
    on_github = await found(copy, await head(copy))
    await in_copy(
        copy,
        *("switch", "--quiet", "--no-track", "--create", copy.run_branch),
        on_github.run_branch,
    )
    await in_copy(copy, "update-ref", TAKEN_IN, on_github.run_branch)
    return on_github


async def fetch(copy: WorkingCopy) -> OnGitHub:
    """Brings each branch of the remote in `copy` up to date, and leaves its run branch
    and its files as they are."""
    async with bundle_of(copy.remote, copy.user) as bundle:
        await in_copy(
            copy,
            # Pruned, so a branch that's gone from GitHub doesn't look like it's there.
            *("fetch", "--quiet", "--prune", "--no-tags", "--no-recurse-submodules"),
            str(bundle),
            "+refs/heads/*:refs/remotes/origin/*",
            f"+HEAD:{DEFAULT_BRANCH}",
        )
    default = await in_copy(copy, "rev-parse", f"{DEFAULT_BRANCH}^{{commit}}")
    return await found(copy, CommitId(default))


async def found(copy: WorkingCopy, default_branch: CommitId) -> OnGitHub:
    run_branch = f"refs/remotes/origin/{copy.run_branch}^{{commit}}"
    tip = CommitId(await in_copy(copy, "rev-parse", "--verify", run_branch))
    held = await in_copy(copy, "merge-base", default_branch, tip)
    return OnGitHub(tip, default_branch, CommitId(held))


async def fetch_missing(copy: WorkingCopy, commits: Iterable[CommitId]) -> None:
    """Fetches each of `commits` that the working copy lacks, such as one that a
    rewritten run branch no longer holds.

    Raises GitError when the remote no longer has one of them.
    """
    missing = [
        commit
        for commit in dict.fromkeys(commits)
        if not await succeeds(copy, "cat-file", "-e", f"{commit}^{{commit}}")
    ]
    if not missing:
        return
    # A ref for each, so git doesn't clean the commit up.
    refs = [f"refs/software-factory/commits/{commit}" for commit in missing]
    wanted = [f"{commit}:{ref}" for commit, ref in zip(missing, refs, strict=True)]
    with tempfile.TemporaryDirectory(prefix="fetch-") as folder:
        repo = Path(folder)
        await git("init", "--quiet", "--bare", cwd=repo)
        try:
            await git(
                *("fetch", "--quiet", "--no-tags", "--", copy.remote.url, *wanted),
                cwd=repo,
                token=copy.remote.token,
            )
        except GitError as error:
            names = ", ".join(f"`{commit}`" for commit in missing)
            message = (
                "The run branch on GitHub no longer holds these commits, which the run"
                f" goes by, and they couldn't be fetched: {names}. {error}"
            )
            raise GitError(message) from error
        async with bundle_from(repo, copy.user, refs) as bundle:
            await in_copy(
                copy,
                *("fetch", "--quiet", "--no-tags", "--no-recurse-submodules"),
                *(str(bundle), *(f"{ref}:{ref}" for ref in refs)),
            )


async def merge(copy: WorkingCopy, tip: CommitId) -> None:
    """Merges `tip`, the run branch's last commit on GitHub, into the working copy, and
    keeps the copy's changes that aren't committed (TR-744-3).

    Raises MergeFailedError when the merge conflicts, when git refuses it because of
    those changes, or when the copy already holds a merge that was never finished.
    """
    before = await in_copy(copy, "for-each-ref", "--format=%(objectname)", TAKEN_IN)
    rewritten = bool(before) and not await holds(copy, tip, CommitId(before))
    if not rewritten and await holds(copy, CommitId("HEAD"), tip):
        return
    if await merging(copy):
        # Undoing a merge that was already there would throw away its changes.
        message = failed_merge("The copy holds a merge that was never finished.")
        raise MergeFailedError(message)
    staged = None
    try:
        # Nothing stays staged, since git refuses a merge while anything is, even a file
        # the merge doesn't touch.
        staged = await in_copy(copy, "write-tree")
        await in_copy(copy, "reset", "--quiet")
        # A commit with the files of a rewritten branch, that comes after what the
        # branch was. Merged as it is, the new branch would conflict with its own old
        # commits, or have the ones it dropped put back.
        merged = (
            await in_copy(
                copy,
                *(*await as_committer(), "commit-tree", f"{tip}^{{tree}}"),
                *("-p", before, "-p", tip, "-m", f"Rewrite `{copy.run_branch}`"),
            )
            if rewritten
            else tip
        )
        await in_copy(
            copy,
            *await as_committer(),
            # The project's hooks can need an environment that isn't built yet.
            *("-c", f"core.hooksPath={os.devnull}"),
            *("merge", "--quiet", "--no-edit"),
            *("-m", f"Merge the newer commits of `{copy.run_branch}`", merged),
        )
        await in_copy(copy, "update-ref", TAKEN_IN, tip)
    except GitError as error:
        why = str(error)
        # Git refuses some merges before it starts them, and then there's nothing to
        # undo.
        if await merging(copy):
            conflicts = await in_copy(copy, "diff", "--name-only", "--diff-filter=U")
            if conflicts:
                files = ", ".join(f"`{file}`" for file in conflicts.splitlines())
                why = f"These files conflict: {files}."
            await in_copy(copy, "merge", "--abort")
        if staged is not None:
            await in_copy(copy, "read-tree", staged)
        raise MergeFailedError(failed_merge(why)) from error


def failed_merge(why: str) -> str:
    return (
        "The run branch on GitHub has newer commits, and they couldn't be merged into"
        " the run's working copy, which is as it was. A new fix request has the copy"
        f" made again from the run branch on GitHub. {why}"
    )


async def merging(copy: WorkingCopy) -> bool:
    """Whether the working copy is in the middle of a merge."""
    return await succeeds(copy, "rev-parse", "--verify", "--quiet", "MERGE_HEAD")


async def holds(copy: WorkingCopy, commit: CommitId, earlier: CommitId) -> bool:
    """Whether `earlier` is `commit` or in its history. False for an `earlier` that the
    working copy doesn't have."""
    return await succeeds(copy, "merge-base", "--is-ancestor", earlier, commit)


async def succeeds(copy: WorkingCopy, *args: str) -> bool:
    try:
        await in_copy(copy, *args)
    except GitError:
        return False
    return True


@dataclass(frozen=True)
class NewerCommit:
    id: CommitId
    subject: str
    # Each path it changed.
    files: frozenset[str]


@dataclass(frozen=True)
class NewerChanges:
    """What changed on the run branch on GitHub after one of its commits."""

    # Each commit, oldest first, that changed a file. A merge is one commit, and the
    # commits it brought in aren't listed. When someone rewrote the branch, a commit
    # that makes the same change as one the branch had before isn't listed either, nor
    # is a commit of the default branch.
    commits: list[NewerCommit]
    # Each path that changed.
    files: frozenset[str]


async def changes_since(
    copy: WorkingCopy, start: CommitId, on_github: OnGitHub
) -> NewerChanges:
    tip = on_github.run_branch
    log = await in_copy(
        copy,
        *("log", "-z", "--reverse", "--first-parent", "--format=%H %s"),
        *("--right-only", "--cherry-pick", f"{start}...{tip}"),
        f"^{on_github.default_held}",
    )
    commits = []
    # Not by line, since a subject can hold a character that Python ends a line at.
    for entry in filter(None, log.split("\0")):
        commit_id, _, subject = entry.partition(" ")
        files = await files_between(copy, f"{commit_id}^1", commit_id)
        if files:
            commits.append(NewerCommit(CommitId(commit_id), subject, files))
    if await holds(copy, tip, start):
        changed = frozenset().union(*(commit.files for commit in commits))
    else:
        # The commits of a rewritten branch don't say what it dropped, or what it took
        # in from the default branch.
        changed = await files_between(copy, start, tip)
    return NewerChanges(commits, changed)


async def files_between(copy: WorkingCopy, start: str, end: str) -> frozenset[str]:
    """Each path that differs between the two commits."""
    names = await in_copy(copy, "diff", "--name-only", "-z", "--no-renames", start, end)
    return frozenset(path for path in names.split("\0") if path)
