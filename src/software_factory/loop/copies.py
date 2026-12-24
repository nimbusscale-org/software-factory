"""Where each of a run's copies is in the run's copies folder (TD-381-1), at a path
that names its job (TD-381-2), and how the run removes them."""

import asyncio
import grp
import shutil
from dataclasses import fields
from typing import TYPE_CHECKING

from software_factory.role_users import RoleUser, RoleUsers, remove_as

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.api import Repo


def working_copy_path(copies: Path, repo: Repo) -> Path:
    return copies / "working-copy" / repo.name


def round_copies(copies: Path, round_number: int) -> Path:
    """The folder of the round's copies: each reviewer's review copy and the fact
    checker's check copy, each at its role's user's name."""
    return copies / f"round-{round_number}"


def decision_review_copies(copies: Path) -> Path:
    """The folder of the decision reviewer's review copy, and of the fact checker's
    check copy for its findings, each at its role's user's name."""
    return copies / "decision-review"


def fix_check_copies(copies: Path, round_number: int, check_number: int) -> Path:
    """The folder of the fix validator's validation copy for one of its checks of the
    implementer's answers after the round, at its user's name."""
    return copies / f"round-{round_number}-fix-check-{check_number}"


def fix_request_check_copies(copies: Path, fix_request: str, check_number: int) -> Path:
    """The folder of the fix validator's validation copy for one of its checks of the
    answer to the fix request with the ID `fix_request`, at its user's name."""
    return copies / f"{fix_request}-check-{check_number}"


async def empty_copies(copies: Path, users: RoleUsers) -> None:
    """Removes each copy in the copies folder, and each folder that holds one, but not
    the copies folder itself. The SFE mounts the copies folder (TD-381-1), so it can't
    be removed from inside the SFE."""
    for job in await asyncio.to_thread(listed, copies):
        for copy in await asyncio.to_thread(listed, job):
            user = await asyncio.to_thread(owner, copy, users)
            if user is None:
                await asyncio.to_thread(shutil.rmtree, copy)
            else:
                await remove_as(user, copy)
        await asyncio.to_thread(job.rmdir)


def listed(folder: Path) -> list[Path]:
    """The folders in `folder`, or none when there's no such folder."""
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.iterdir() if path.is_dir())


def owner(copy: Path, users: RoleUsers) -> RoleUser | None:
    """The role's user whose group the copy has, which owns the files the role left in
    it (TD-32), or None for a copy only the workflow's user made."""
    group = grp.getgrgid(copy.stat().st_gid).gr_name
    each: list[RoleUser] = [getattr(users, field.name) for field in fields(users)]
    return next((user for user in each if user.group == group), None)
