"""The run branch as GitHub has it, in the working copy a continuation goes on in: a
copy made again from it, or a kept one that takes in what it lacks."""

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId, GitError
from software_factory.git.working_copy import (
    as_committer,
    bundle_of,
    clone_at,
    head,
    in_copy,
)

if TYPE_CHECKING:
    from software_factory.git.working_copy import WorkingCopy

# Where a fetch keeps the default branch's last commit. The clone's own
# `refs/remotes/origin/HEAD` can name another branch, since a bundle doesn't say which
# branch its HEAD is.
DEFAULT_BRANCH = "refs/software-factory/default-branch"


class MergeFailedError(GitError):
    """The run branch's commits on GitHub couldn't be merged into the working copy. The
    copy is as it was. The message says why."""


@dataclass(frozen=True)
class OnGitHub:
    """The project's branches on GitHub, as a continuation found them when it started or
    was last resumed."""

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


async def merge(copy: WorkingCopy, tip: CommitId) -> None:
    """Merges `tip`, the run branch's last commit on GitHub, into the working copy, and
    keeps the copy's changes that aren't committed (TR-744-3).

    Raises MergeFailedError when the merge conflicts, or git refuses it because of those
    changes.
    """
    if await holds(copy, CommitId("HEAD"), tip):
        return
    if await merging(copy):
        # Undoing a merge the implementer left would throw away its changes.
        message = failed_merge("The copy holds a merge that was never finished.")
        raise MergeFailedError(message)
    try:
        await in_copy(
            copy,
            *await as_committer(),
            # The project's hooks can need its environment, which a new SFE's project
            # setup hasn't built.
            *("-c", f"core.hooksPath={os.devnull}"),
            *("merge", "--quiet", "--no-edit"),
            *("-m", f"Merge the newer commits of `{copy.run_branch}`", tip),
        )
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


async def commits_between(
    copy: WorkingCopy, start: CommitId, end: CommitId
) -> list[NewerCommit]:
    """Each commit after `start` up to `end`, oldest first, that changed a file. A merge
    is one commit, and the commits it brought in aren't listed."""
    log = await in_copy(
        copy, "log", "--reverse", "--first-parent", "--format=%H %s", f"{start}..{end}"
    )
    commits = []
    for line in log.splitlines():
        commit_id, _, subject = line.partition(" ")
        files = await files_between(copy, CommitId(f"{commit_id}^1"), commit_id)
        if files:
            commits.append(NewerCommit(CommitId(commit_id), subject, files))
    return commits


async def files_between(copy: WorkingCopy, start: str, end: str) -> frozenset[str]:
    """Each path that differs between the two commits."""
    names = await in_copy(copy, "diff", "--name-only", "-z", "--no-renames", start, end)
    return frozenset(path for path in names.split("\0") if path)
