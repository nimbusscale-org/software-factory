"""The planner's copy of the project's repo, which belongs to the planner's user
(TD-32).

Every git command in it runs as the planner's user (TD-33). The workflow reads the
planner's changes through a bare clone of its own.
"""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId, git
from software_factory.git.review_copy import BASE_COMMIT_AUTHOR
from software_factory.git.working_copy import bare_clone, bundle_from
from software_factory.role_users import remove_as, run_as, share_folder

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from software_factory.git.working_copy import Remote
    from software_factory.role_users import RoleUser

# Where the workflow's clone keeps the commit that holds the planner's changes.
CHANGES_REF = "refs/factory/planner-changes"

# The commit that holds the planner's changes is the factory's own, so it has a fixed
# author.
FACTORY_IDENTITY = (
    *("-c", f"user.name={BASE_COMMIT_AUTHOR['GIT_AUTHOR_NAME']}"),
    *("-c", f"user.email={BASE_COMMIT_AUTHOR['GIT_AUTHOR_EMAIL']}"),
)


@dataclass(frozen=True)
class PlannerCopy:
    path: Path
    # The planner's user, which owns the copy.
    user: RoleUser
    # A bare clone of the remote, of the workflow's own. It reads the copy's commits
    # through git's alternates file, and none of the copy's config (TD-33).
    clone: Path
    head_branch: str
    # The commit the PR's head branch branched off its base branch at.
    branch_point: CommitId


@dataclass(frozen=True)
class PullRequestBranches:
    head: str
    base: str


@asynccontextmanager
async def planner_copy(
    remote: Remote, branches: PullRequestBranches, path: Path, user: RoleUser
) -> AsyncIterator[PlannerCopy]:
    """Clones the PR's head branch at `path`, with its git history, and removes it at
    the end (TR-406-1).

    The copy has no other branch, and no project setup, since the planner doesn't run
    the project's code. It belongs to `user` and its group. Its parent folder gets that
    group too, so it can't be the folder of another role's copy.
    """
    try:
        await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(share_folder, path.parent, user, 0o770)
        await run_as(user, "mkdir", "--mode=750", "--", str(path))
        async with bare_clone(remote) as clone:
            branch_point = CommitId(
                await git(
                    "merge-base",
                    f"refs/heads/{branches.base}",
                    f"refs/heads/{branches.head}",
                    cwd=clone,
                )
            )
            refs = (f"refs/heads/{branches.head}",)
            async with bundle_from(clone, user, refs) as bundle:
                # The branch is named, since a bundle of named refs holds no HEAD.
                await git(
                    *("clone", "--quiet", "--branch", branches.head, "--"),
                    *(str(bundle), str(path)),
                    cwd=path,
                    user=user,
                )
            await git("remote", "set-url", "origin", remote.url, cwd=path, user=user)
            alternates = clone / "objects" / "info" / "alternates"
            objects = path / ".git" / "objects"
            await asyncio.to_thread(alternates.write_text, f"{objects}\n")
            yield PlannerCopy(
                path=path,
                user=user,
                clone=clone,
                head_branch=branches.head,
                branch_point=branch_point,
            )
    finally:
        await remove_as(user, path)


async def planner_changes(copy: PlannerCopy) -> CommitId:
    """A commit on the head branch's tip that holds the planner's changes as they
    stand, kept at CHANGES_REF in the workflow's clone.

    The copy's branch, its files and what git shows the planner as changed stay as they
    are.
    """
    path, user = copy.path, copy.user
    await git("add", "--all", cwd=path, user=user)
    tree = await git("write-tree", cwd=path, user=user)
    # Unstaged again, so `git diff` still shows the planner each of its changes.
    await git("reset", "--quiet", cwd=path, user=user)
    changes = CommitId(
        await git(
            *FACTORY_IDENTITY,
            *("commit-tree", "--no-gpg-sign", "-p", "HEAD"),
            *("-m", "The planner's changes", tree),
            cwd=path,
            user=user,
        )
    )
    await git("update-ref", CHANGES_REF, changes, cwd=copy.clone)
    return changes


async def changes_diff(copy: PlannerCopy, changes: CommitId) -> str:
    """The PR's changes since its head branch branched off its base branch, with the
    planner's `changes`, as a diff (TR-406-2)."""
    return await git(
        *("diff", "--no-color", "--no-ext-diff", "--no-textconv"),
        *(copy.branch_point, changes),
        cwd=copy.clone,
    )


@asynccontextmanager
async def changes_bundle(copy: PlannerCopy, user: RoleUser) -> AsyncIterator[Path]:
    """A bundle of the head branch and CHANGES_REF, which the role's user can read."""
    refs = (f"refs/heads/{copy.head_branch}", CHANGES_REF)
    async with bundle_from(copy.clone, user, refs) as bundle:
        yield bundle
