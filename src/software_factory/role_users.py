"""The Linux users the roles run as in the SFE (TD-32), and how the workflow runs a
command as one of them and shares a folder with one."""

import asyncio
import grp
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

# The scripts in the SFE's image, from the same commit as this code.
AS_ROLE = Path("/factory/tools/as-role.sh")
CLAUDE_AS_ROLE = Path("/factory/tools/claude-as-role.sh")

# A folder every role's user can open, for a command that names its paths in full. A
# command runs in the folder it's started from, and the workflow's own folder is one
# no role's user can open.
ANY_ROLE_CAN_OPEN = Path("/")


class RoleCommandError(Exception):
    """A command the workflow ran as a role's user failed. The message says why."""


@dataclass(frozen=True)
class RoleUser:
    name: str
    # The role's group, which the workflow's user is in, so the workflow reads and
    # writes the role's files through it.
    group: str
    home: Path
    # The script that runs a command as a role's user.
    as_role: Path = AS_ROLE

    def command(self, *command: str) -> tuple[str, ...]:
        """The command line that runs `command` as this user, in the folder it's
        started from, with a clean environment."""
        bash = shutil.which("bash")
        if bash is None:
            message = "bash isn't installed, or isn't on the PATH."
            raise RoleCommandError(message)
        return (bash, str(self.as_role), self.name, *command)


@dataclass(frozen=True)
class RoleUsers:
    implementer: RoleUser
    quality_reviewer: RoleUser
    doc_reviewer: RoleUser
    decision_reviewer: RoleUser
    fact_checker: RoleUser
    fix_validator: RoleUser
    planner: RoleUser
    plan_reviewer: RoleUser


def sfe_role_user(name: str) -> RoleUser:
    """A role's user as the SFE's image makes it, with a group of the same name."""
    return RoleUser(name=name, group=name, home=Path("/home") / name)


SFE_ROLE_USERS = RoleUsers(
    implementer=sfe_role_user("implementer"),
    quality_reviewer=sfe_role_user("quality-reviewer"),
    doc_reviewer=sfe_role_user("doc-reviewer"),
    decision_reviewer=sfe_role_user("decision-reviewer"),
    fact_checker=sfe_role_user("fact-checker"),
    fix_validator=sfe_role_user("fix-validator"),
    planner=sfe_role_user("planner"),
    plan_reviewer=sfe_role_user("plan-reviewer"),
)


async def run_as(user: RoleUser, *command: str, given: bytes | None = None) -> bytes:
    """Runs `command` as the role's user, with `given` on its standard input, and hands
    back what it printed.

    Raises RoleCommandError when it fails.
    """
    process = await asyncio.create_subprocess_exec(
        *user.command(*command),
        cwd=ANY_ROLE_CAN_OPEN,
        stdin=asyncio.subprocess.DEVNULL if given is None else asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate(given)
    if process.returncode != 0:
        error = stderr.decode(errors="replace").strip()
        message = f"{' '.join(command)} failed as the user {user.name}: {error}"
        raise RoleCommandError(message)
    return stdout


def group_id(user: RoleUser) -> int:
    return grp.getgrnam(user.group).gr_gid


def share_folder(path: Path, user: RoleUser, mode: int) -> None:
    """Gives the folder at `path` the role's group, and `mode`."""
    os.chown(path, -1, group_id(user))
    path.chmod(mode)


def share_tree(path: Path, user: RoleUser) -> None:
    """Gives everything in the folder at `path` the role's group, which can read and
    write it, and gives other users no access to the folder."""
    gid = group_id(user)
    share_folder(path, user, 0o770)
    for folder, folders, files in os.walk(path):
        for name in (*folders, *files):
            entry = Path(folder) / name
            os.chown(entry, -1, gid, follow_symlinks=False)
            mode = entry.lstat().st_mode
            if stat.S_ISLNK(mode):
                continue
            added = stat.S_IRGRP | stat.S_IWGRP
            if stat.S_ISDIR(mode) or mode & stat.S_IXUSR:
                added |= stat.S_IXGRP
            entry.chmod(stat.S_IMODE(mode) | added)


# Run as the role's user, with the folder as its one argument. It gives the role's
# user write access to each of its own files first, since a project's tests can leave
# a read-only folder. It can't change the workflow's files, so chmod's errors are left
# out.
EMPTY_FOLDER = (
    'chmod -R u+rwX -- "$1" 2>/dev/null;'
    ' find "$1" -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +'
)


async def remove_as(user: RoleUser, path: Path) -> None:
    """Removes the folder at `path`, which holds files of the role's user.

    The role's user deletes what's in the folder, since the workflow's user can't
    delete a file in a folder the role's user made. The workflow's user then deletes
    the folder.
    """
    if not await asyncio.to_thread(path.exists):
        return
    await run_as(user, "sh", "-c", EMPTY_FOLDER, "sh", str(path))
    await asyncio.to_thread(shutil.rmtree, path)
