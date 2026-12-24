"""The acceptance test files a continuation takes in: from the acceptance branch
(FR-744-2), and from the commits on the run branch that the run didn't make."""

from typing import TYPE_CHECKING

from software_factory.git.command import CommitId
from software_factory.git.run_branch import commits_between, holds
from software_factory.git.working_copy import commit_files, head, in_copy
from software_factory.loop.acceptance import (
    AcceptanceBranchError,
    TakenTests,
    acceptance_branch_name,
    branch_changes,
    branch_tip,
    check_out,
    clash_reason,
    clashes_with,
    finished,
    fork_of,
    paths_at,
)
from software_factory.loop.job_list import from_json

if TYPE_CHECKING:
    from collections.abc import Collection

    from software_factory.git.run_branch import OnGitHub
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.loop.run_context import RunContext

HEAD = CommitId("HEAD")


async def take_in(context: RunContext, on_github: OnGitHub) -> None:
    """Meets FR-744-2, as a job of the fix request the job list is at, and brings
    `context.taken` up to date with the run branch on GitHub.

    Raises AcceptanceBranchError when a file clashes with the default branch
    (FR-744-18).
    """
    copy, taken, jobs = context.working_copy, context.taken, context.jobs
    job = jobs.next_job("acceptance_commit")
    if job.handed_back is not None:
        made = from_json(CommitId, job.handed_back.get("commit"))
        # A working copy made again since can lack the commit, and then the files as
        # that job took them in aren't in the run's work.
        if await holds(copy, HEAD, made):
            taken.become(from_json(TakenTests, job.handed_back.get("taken")))
        await take_in_others(copy, taken, on_github)
        return
    # First, so the acceptance branch's version wins over someone else's on the run
    # branch.
    await take_in_others(copy, taken, on_github)
    branch = acceptance_branch_name(context.issue.number)
    tip = await branch_tip(copy, branch)
    if tip is not None:
        await take_from_branch(copy, taken, (branch, tip), on_github.default_branch)
    finished(jobs, tip, await head(copy), taken)


async def take_in_others(
    copy: WorkingCopy, taken: TakenTests, on_github: OnGitHub
) -> None:
    """Has each acceptance test file that someone else changed on the run branch since
    `taken.run_branch` go back to their version (FR-597-1), and no longer count as put
    back (FR-744-19)."""
    tip = on_github.run_branch
    settled = await changed_by_others(copy, taken.run_branch, on_github)
    on_branch = await paths_at(copy, tip) if settled else {}
    for file in settled.intersection(taken.from_branch):
        taken.changed.discard(file)
        version = taken.versions.pop(file, tip)
        if file in on_branch:
            # A version that isn't on GitHub was merged with theirs, so only the
            # working copy's own commit holds both.
            merged = not await holds(copy, tip, version)
            taken.versions[file] = await head(copy) if merged else tip
    taken.run_branch = tip


async def changed_by_others(
    copy: WorkingCopy, since: CommitId | None, on_github: OnGitHub
) -> frozenset[str]:
    """Each path that the commits on the run branch on GitHub after `since` changed. No
    path when `since` is None, as `TakenTests.run_branch` is while the run has no PR."""
    if since is None:
        return frozenset()
    commits = await commits_between(copy, since, on_github.run_branch)
    return frozenset().union(*(commit.files for commit in commits))


async def take_from_branch(
    copy: WorkingCopy,
    taken: TakenTests,
    acceptance: tuple[str, CommitId],
    default_branch: CommitId,
) -> None:
    """Commits each file that `acceptance`, the acceptance branch's name and its last
    commit, has added, changed or deleted since the run last took it."""
    branch, tip = acceptance
    fork = await fork_of(copy, branch, tip, default_branch)
    added, others = await branch_changes(copy, fork, tip)
    now = await paths_at(copy, tip)
    before = {
        commit: await paths_at(copy, commit)
        for commit in set(taken.from_branch.values())
    }
    last_taken = {file: before[c].get(file) for file, c in taken.from_branch.items()}
    differ = [
        file
        for file in (*added, *others)
        if file not in last_taken or now.get(file) != last_taken[file]
    ]
    # Not each file that `added` lacks, which can be one that the default branch has
    # too.
    gone = [file for file in taken.from_branch if file not in now]
    to_take = list(dict.fromkeys([*differ, *gone]))
    on_default = await paths_at(copy, default_branch)
    clashes = [
        file for file in to_take if file in others or clashes_with(file, on_default)
    ]
    if clashes:
        # Every one, not only as many as `listed` gives, since whoever fixes the branch
        # has to find each of them.
        files = ", ".join(f"`{file}`" for file in sorted(clashes))
        raise AcceptanceBranchError(clash_reason(branch, files))
    if not to_take:
        return
    changed = [file for file in to_take if file in now]
    if changed:
        await check_out(copy, tip, changed)
    if gone:
        await in_copy(
            copy,
            *("--literal-pathspecs", "rm", "--quiet", "--force", "--ignore-unmatch"),
            *("--", *gone),
        )
    # Only these files, since a kept working copy can hold changes the implementer
    # hasn't finished.
    await commit_files(
        copy, to_take, f"Take in the changed acceptance tests from `{branch}`"
    )
    count_as_taken(taken, changed, gone, await head(copy))


def count_as_taken(
    taken: TakenTests, changed: Collection[str], gone: Collection[str], commit: CommitId
) -> None:
    for file in changed:
        taken.versions[file] = taken.from_branch[file] = commit
    for file in gone:
        taken.versions.pop(file, None)
        del taken.from_branch[file]
    taken.deleted.difference_update(changed)
    taken.deleted.update(gone)
    # Meets FR-744-19.
    taken.changed.difference_update(changed, gone)


async def not_on_github(
    copy: WorkingCopy, taken: TakenTests, on_the_pr: CommitId
) -> dict[str, CommitId]:
    """Each acceptance test file in `taken.versions` whose version isn't in the PR's
    last commit on GitHub, `on_the_pr`, or its history."""
    held = {
        version: await holds(copy, on_the_pr, version)
        for version in set(taken.versions.values())
    }
    return {file: v for file, v in taken.versions.items() if not held[v]}
