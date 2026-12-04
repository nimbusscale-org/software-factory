"""The planner's copy of the project's repo, which belongs to the planner's user
(TD-32).

Every git command in it runs as the planner's user, for the reason the working copy's
do (TD-33).
"""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId, git
from software_factory.git.review_copy import BASE_COMMIT_AUTHOR, base_commit
from software_factory.git.working_copy import bare_clone, bundle_from
from software_factory.loop.contract import TargetFolder, make
from software_factory.role_users import remove_as, run_as, share_folder

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from software_factory.git.working_copy import Remote
    from software_factory.loop.acceptance import AcceptanceTests
    from software_factory.role_users import RoleUser

# The commit that adds the acceptance test files is the factory's own, so it has a fixed
# author, as a review copy's commits do. Git run as a role's user takes no environment,
# so the author is given as config.
FACTORY_IDENTITY = (
    *("-c", f"user.name={BASE_COMMIT_AUTHOR['GIT_AUTHOR_NAME']}"),
    *("-c", f"user.email={BASE_COMMIT_AUTHOR['GIT_AUTHOR_EMAIL']}"),
)


@dataclass(frozen=True)
class PlannerCopy:
    path: Path
    # The planner's user, which owns the copy.
    user: RoleUser
    # The default branch's last commit, as the copy has it.
    start: CommitId
    # The commit the planner's work starts from: the one that adds the acceptance test
    # files, or `start` when the issue has none.
    base: CommitId
    # Each acceptance test file in the copy, as a path from the repo's root.
    acceptance_test_files: tuple[str, ...]


@asynccontextmanager
async def planner_copy(
    remote: Remote, path: Path, user: RoleUser, acceptance: AcceptanceTests | None
) -> AsyncIterator[PlannerCopy]:
    """Clones the remote's default branch at `path`, and removes it at the end.

    The copy has the default branch's whole history, and the issue's acceptance branch,
    whose files are committed on top of the default branch (TR-55). The project setup
    has run in it (TR-55). The copy belongs to `user` and its group. Its parent folder
    gets that group too, so it can't be the folder of another role's copy.

    Raises ContractError when the project setup fails in it (TR-57).
    """
    try:
        await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(share_folder, path.parent, user, 0o770)
        await run_as(user, "mkdir", "--mode=750", "--", str(path))
        async with bare_clone(remote) as clone:
            default_branch = await git("symbolic-ref", "--short", "HEAD", cwd=clone)
            # Only these branches, since the planner reads only the default branch
            # and the issue's acceptance branch (TR-55).
            branches = [default_branch]
            if acceptance is not None:
                branches.append(acceptance.branch)
            refs = [f"refs/heads/{branch}" for branch in branches]
            async with bundle_from(clone, user, refs) as bundle:
                # The branch is named, since the bundle's HEAD can't tell the
                # default branch from another branch at the same commit.
                await git(
                    *("clone", "--quiet", "--branch", default_branch, "--"),
                    *(str(bundle), str(path)),
                    cwd=path,
                    user=user,
                )
        await git("remote", "set-url", "origin", remote.url, cwd=path, user=user)
        start = await head_of(path, user)
        files: tuple[str, ...] = ()
        if acceptance is not None:
            files = acceptance.files
            # Committed, so `git status` shows the planner only its own work.
            await git(
                *("--literal-pathspecs", "checkout", acceptance.tip, "--", *files),
                cwd=path,
                user=user,
            )
            message = f"Add the acceptance tests from `{acceptance.branch}`"
            await git(*FACTORY_IDENTITY, *base_commit(message), cwd=path, user=user)
        base = await head_of(path, user)
        await make("setup", TargetFolder(path, "the planner's copy", user))
        yield PlannerCopy(
            path=path, user=user, start=start, base=base, acceptance_test_files=files
        )
    finally:
        await remove_as(user, path)


async def head_of(path: Path, user: RoleUser) -> CommitId:
    return CommitId(await git("rev-parse", "HEAD^{commit}", cwd=path, user=user))
