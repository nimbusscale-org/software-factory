"""Tests of the answers the implementer gets when Claude Code asks for an approval, such
as for an edit of a file on Claude Code's own list of protected paths."""

import asyncio
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import (
    PermissionResultAllow,
    PermissionResultDeny,
    ToolPermissionContext,
)

from software_factory.roles.definition import role_options
from software_factory.roles.implementer import implementer

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

EDIT_TOOLS = ("Edit", "Write")


@pytest.fixture
def working_copy(tmp_path: Path) -> Path:
    """A working copy with files Claude Code protects, a `.git`, links that lead to
    places the implementer can't edit, and a file next to the working copy."""
    copy = tmp_path / "copy"
    for file in (
        "lefthook.yml",
        ".claude/settings.json",
        ".git/config",
        ".git/hooks/pre-commit",
    ):
        (copy / file).parent.mkdir(parents=True, exist_ok=True)
        (copy / file).write_text("before\n")
    # Its path starts with the working copy's path, as text.
    outside = tmp_path / "copy-of-another-role"
    outside.mkdir()
    (outside / "notes.md").write_text("before\n")
    (copy / "link_to_git_config").symlink_to(copy / ".git" / "config")
    (copy / "link_to_git").symlink_to(copy / ".git")
    (copy / "link_to_outside_file").symlink_to(outside / "notes.md")
    (copy / "link_to_outside").symlink_to(outside)
    return copy


def answer(
    cwd: Path, tool: str, tool_input: dict[str, JsonValue]
) -> PermissionResultAllow | PermissionResultDeny:
    """What the implementer's callback answers when Claude Code asks it about the
    call."""
    options = role_options(implementer(()), cwd, None)
    # In `dontAsk`, Claude Code refuses the call itself and never asks the callback.
    assert options.permission_mode == "default"
    assert options.can_use_tool is not None

    async def ask() -> PermissionResultAllow | PermissionResultDeny:
        assert options.can_use_tool is not None
        context = ToolPermissionContext(tool_use_id="tool-use")
        return await options.can_use_tool(tool, tool_input, context)

    return asyncio.run(ask())


def edit_input(tool: str, file_path: str) -> dict[str, JsonValue]:
    if tool == "Write":
        return {"file_path": file_path, "content": "after\n"}
    return {
        "file_path": file_path,
        "old_string": "before",
        "new_string": "after",
        "replace_all": False,
    }


@pytest.mark.parametrize("tool", EDIT_TOOLS)
@pytest.mark.parametrize(
    "file",
    [
        "lefthook.yml",
        ".claude/settings.json",
        # A new file, in a folder that isn't there yet.
        ".claude/skills/tiles/SKILL.md",
        # Their names start with `.git`, but they aren't in it.
        ".gitmodules",
        ".github/workflows/ci.yml",
    ],
)
def test_implementer_can_edit_a_file_claude_code_protects(
    working_copy: Path, tool: str, file: str
) -> None:
    result = answer(working_copy, tool, edit_input(tool, str(working_copy / file)))

    # TR-739-1.
    assert isinstance(result, PermissionResultAllow)


@pytest.mark.parametrize("tool", EDIT_TOOLS)
def test_implementer_can_edit_in_a_working_copy_whose_path_has_a_link(
    working_copy: Path, tool: str
) -> None:
    link = working_copy.parent / "link_to_copy"
    link.symlink_to(working_copy)

    result = answer(link, tool, edit_input(tool, str(link / "lefthook.yml")))

    # TR-739-1.
    assert isinstance(result, PermissionResultAllow)


@pytest.mark.parametrize("tool", EDIT_TOOLS)
@pytest.mark.parametrize(
    "file",
    [
        ".git/config",
        ".git/hooks/pre-commit",
        # A new file.
        ".git/hooks/post-checkout",
        ".claude/../.git/config",
        "link_to_git_config",
        "link_to_git/hooks/post-checkout",
    ],
)
def test_edit_in_git_folder_is_refused_and_the_session_goes_on(
    working_copy: Path, tool: str, file: str
) -> None:
    result = answer(working_copy, tool, edit_input(tool, f"{working_copy}/{file}"))

    # TR-739-1: the files in the working copy's `.git` stay refused.
    assert isinstance(result, PermissionResultDeny)
    # TR-739-1: the refusal doesn't end the implementer's session.
    assert not result.interrupt


@pytest.mark.parametrize("tool", EDIT_TOOLS)
@pytest.mark.parametrize(
    "file",
    [
        "../copy-of-another-role/notes.md",
        "link_to_outside_file",
        "link_to_outside/new.md",
    ],
)
def test_edit_outside_the_working_copy_is_refused_and_the_session_goes_on(
    working_copy: Path, tool: str, file: str
) -> None:
    result = answer(working_copy, tool, edit_input(tool, f"{working_copy}/{file}"))

    # TR-739-1: only files in the working copy can be changed.
    assert isinstance(result, PermissionResultDeny)
    # TR-739-1: the refusal doesn't end the implementer's session.
    assert not result.interrupt


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        pytest.param(
            "Bash", {"command": "sed -i s/before/after/ lefthook.yml"}, id="shell"
        ),
        # It names a file the implementer can edit, but isn't an `Edit` or a `Write`.
        pytest.param("Other", {"file_path": "lefthook.yml"}, id="other-tool"),
    ],
)
def test_other_call_that_needs_an_approval_is_refused_and_the_session_goes_on(
    working_copy: Path, tool: str, tool_input: dict[str, JsonValue]
) -> None:
    result = answer(working_copy, tool, tool_input)

    # TR-36: the callback approves only an `Edit` or a `Write`.
    assert isinstance(result, PermissionResultDeny)
    # TR-36: the refusal doesn't end the implementer's session.
    assert not result.interrupt
