"""Answers Claude Code when it asks whether a role may make a call, for a role that can
edit each file in its working copy (TR-739-1).

Claude Code refuses an edit of a path on a list of its own, such as `lefthook.yml` or a
file in `.claude/`, whatever the permission rules allow. Only in a permission mode that
asks does an approval let the edit through.
"""

import os
import warnings
from pathlib import Path
from typing import TYPE_CHECKING

from claude_agent_sdk import (
    CanUseToolShadowedWarning,
    PermissionResultAllow,
    PermissionResultDeny,
)

if TYPE_CHECKING:
    from claude_agent_sdk import CanUseTool, ToolPermissionContext
    from pydantic import JsonValue

# Each one names the file it changes in its input as `file_path`.
APPROVED_TOOLS = ("Edit", "Write")

REFUSAL = (
    "No one is there to approve this call. The only calls that get an approval are an"
    " `Edit` or a `Write` of a file in the working copy, outside its `.git`, with the"
    " file's absolute path. A shell command never gets one. To change what"
    " such a file holds, use `Edit` or `Write`. To delete, move or rename one, use"
    " `git rm` or `git mv`, which need no approval, after a `git add` of the file when"
    " git doesn't track it. An edit gets no approval either when the workflow's user"
    " can't open a folder on the file's path, such as one whose group has no access to"
    " it."
)

# The Agent SDK warns that it won't ask the callback about a tool the permission rules
# allow. The callback is only for the calls Claude Code asks about, so that's no fault.
warnings.filterwarnings("ignore", category=CanUseToolShadowedWarning)


def edit_approvals(cwd: Path) -> CanUseTool:
    """The callback that approves an edit of a file in the working copy `cwd`, outside
    its `.git`, and refuses every other call it's asked about."""

    async def approve_edits(
        tool: str, tool_input: dict[str, JsonValue], _context: ToolPermissionContext
    ) -> PermissionResultAllow | PermissionResultDeny:
        file = tool_input.get("file_path")
        if tool in APPROVED_TOOLS and isinstance(file, str) and can_edit(cwd, file):
            return PermissionResultAllow()
        # Leaves `interrupt` off, to meet TR-739-2.
        return PermissionResultDeny(message=REFUSAL)

    return approve_edits


def can_edit(cwd: Path, file: str) -> bool:
    """Whether the file is in the working copy and outside its `.git`, once every link
    in its path is followed."""
    # A relative path may start from another folder than `cwd`, and `~` from a home
    # folder, so neither says here which file it is.
    if not Path(file).is_absolute():
        return False
    try:
        path, root, git = (followed(each) for each in (file, cwd, cwd / ".git"))
    except OSError, ValueError:
        return False
    return path.is_relative_to(root) and not path.is_relative_to(git)


def followed(path: str | Path) -> Path:
    """The path with its links followed. The end of it may not exist yet.

    Raises OSError when a part of it can't be read. `Path.resolve` would leave such a
    part as it is, so a link in a folder this process can't open would go unseen.
    """
    return Path(os.path.realpath(path, strict=os.path.ALLOW_MISSING))
