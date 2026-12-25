import asyncio
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import (
    PermissionResultAllow,
    PermissionResultDeny,
    ToolPermissionContext,
)

from software_factory.roles.edit_approvals import edit_approvals

if TYPE_CHECKING:
    from pathlib import Path


def write_answer(cwd: Path, file: str) -> PermissionResultAllow | PermissionResultDeny:
    async def ask() -> PermissionResultAllow | PermissionResultDeny:
        tool_input = {"file_path": file, "content": "after\n"}
        return await edit_approvals(cwd)("Write", tool_input, ToolPermissionContext())

    return asyncio.run(ask())


@pytest.mark.parametrize("file", ["config", "~/notes.md"])
def test_path_that_does_not_say_which_file_it_is_gets_no_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, file: str
) -> None:
    (tmp_path / ".git").mkdir()
    # Otherwise the path would lead outside the working copy from the test's own folder,
    # and be refused for that.
    monkeypatch.chdir(tmp_path)

    result = write_answer(tmp_path, file)

    # TR-739-1, TR-22: `config` can be a file in `.git`, when the role's shell is in
    # it, and `~/notes.md` is outside the working copy.
    assert isinstance(result, PermissionResultDeny)


def test_link_in_a_folder_the_workflow_cannot_open_gets_no_approval(
    tmp_path: Path,
) -> None:
    (tmp_path / ".git").mkdir()
    closed = tmp_path / "closed"
    closed.mkdir()
    (closed / "link").symlink_to(tmp_path / ".git")
    closed.chmod(0o000)

    try:
        result = write_answer(tmp_path, str(closed / "link" / "config"))
    finally:
        closed.chmod(0o700)

    # TR-739-1: a link to `.git` that can't be read isn't taken for a plain folder.
    assert isinstance(result, PermissionResultDeny)
