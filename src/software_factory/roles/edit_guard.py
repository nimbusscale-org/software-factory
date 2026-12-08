"""Refuses a role's edit to one of the run's acceptance test files when FR-597-1 would
have the file put back for it, so the role learns at once, instead of finding its edit
gone.

It doesn't look at the shell, which can still write to the files.
"""

from typing import TYPE_CHECKING

from claude_agent_sdk import HookMatcher

from software_factory.comment_lines import changes_only_comment_lines

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from claude_agent_sdk import HookContext, HookInput, HookJSONOutput
    from claude_agent_sdk.types import HookEvent
    from pydantic import JsonValue

# `Edit` and `Write`, as a hook matcher, since each names the file in its input as
# `file_path`. Other tools that edit files, such as `NotebookEdit`, aren't matched, so
# the guard doesn't cover a role that's given one.
EDIT_TOOLS = "Edit|Write"


def edit_guard_hooks(
    acceptance_test_files: Sequence[str], cwd: Path
) -> dict[HookEvent, list[HookMatcher]] | None:
    """The edit guard's hooks, or None when the run has no acceptance tests.

    `acceptance_test_files` are paths from `cwd`.
    """
    if not acceptance_test_files:
        return None
    locked = {resolved(cwd, file): file for file in acceptance_test_files}

    async def refuse_acceptance_test_edits(
        hook_input: HookInput, _tool_use_id: str | None, _context: HookContext
    ) -> HookJSONOutput:
        if hook_input["hook_event_name"] != "PreToolUse":
            return {}
        tool_input = hook_input["tool_input"]
        path = tool_input.get("file_path")
        if not isinstance(path, str):
            return {}
        target = resolved(cwd, path)
        file = locked.get(target)
        if file is None:
            return {}
        texts = edited(target, hook_input["tool_name"], tool_input)
        if texts is not None and changes_only_comment_lines(file, *texts):
            return {}
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    f"`{file}` is an acceptance test file, in which you can change"
                    " only comment lines: lines that hold a comment and nothing else."
                    " When you think a test in it is wrong, list the test in"
                    " `wrong_acceptance_tests` in your result, with your reason."
                ),
            }
        }

    return {
        "PreToolUse": [
            HookMatcher(matcher=EDIT_TOOLS, hooks=[refuse_acceptance_test_edits])
        ]
    }


def edited(
    target: Path, tool_name: str, tool_input: Mapping[str, JsonValue]
) -> tuple[str, str] | None:
    """The file before and after the tool call, or None when the guard can't tell what
    the call would write."""
    try:
        before = target.read_bytes().decode()
    except OSError, UnicodeDecodeError:
        return None
    if tool_name == "Write":
        content = tool_input.get("content")
        return (before, content) if isinstance(content, str) else None
    old = tool_input.get("old_string")
    new = tool_input.get("new_string")
    if tool_name != "Edit" or not isinstance(old, str) or not isinstance(new, str):
        return None
    if not old or old not in before:
        return None
    count = -1 if tool_input.get("replace_all") is True else 1
    return before, before.replace(old, new, count)


def resolved(cwd: Path, path: str) -> Path:
    """The path with its links followed, so another path to the same file matches."""
    return (cwd / path).resolve()
