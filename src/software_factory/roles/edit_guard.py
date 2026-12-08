"""Refuses a role's edits to the run's acceptance test files, apart from an edit whose
added, removed and changed lines the check can tell are all comment lines (FR-597-1).

It doesn't look at the shell, which can still write to them.
"""

from typing import TYPE_CHECKING

from claude_agent_sdk import HookMatcher

from software_factory.comment_lines import only_comment_lines_differ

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
        file = locked.get(resolved(cwd, path))
        if file is None:
            return {}
        before = text_of(resolved(cwd, path))
        if before is not None:
            after = edited(before, hook_input["tool_name"], tool_input)
            if after is not None and only_comment_lines_differ(file, before, after):
                return {}
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    f"`{file}` is an acceptance test file, so you can change only its"
                    " comment lines: lines that hold a comment and nothing else, and"
                    " that change nothing about how the file is built or run. This"
                    " call changes another line, or one the factory can't tell is a"
                    " comment line. When you think a test in it is wrong, list the"
                    " test in `wrong_acceptance_tests` in your result, with your"
                    " reason."
                ),
            }
        }

    return {
        "PreToolUse": [
            HookMatcher(matcher=EDIT_TOOLS, hooks=[refuse_acceptance_test_edits])
        ]
    }


def resolved(cwd: Path, path: str) -> Path:
    """The path with its links followed, so another path to the same file matches."""
    return (cwd / path).resolve()


def text_of(path: Path) -> str | None:
    """The file's text, or None when it can't be read as UTF-8 text."""
    try:
        return path.read_bytes().decode()
    except OSError, UnicodeDecodeError:
        return None


def edited(text: str, tool: str, tool_input: Mapping[str, JsonValue]) -> str | None:
    """The text the `Edit` or `Write` call would leave, or None when the call's input
    doesn't say, or its `old_string` isn't in `text` as it stands."""
    if tool == "Write":
        content = tool_input.get("content")
        return content if isinstance(content, str) else None
    old, new = tool_input.get("old_string"), tool_input.get("new_string")
    if (
        tool != "Edit"
        or not isinstance(old, str)
        or not isinstance(new, str)
        or not old
    ):
        return None
    if old not in text and "\r\n" in text:
        # The model writes its strings with `\n` alone, and Claude Code matches them
        # to a file whose lines end with `\r\n`.
        old, new = old.replace("\n", "\r\n"), new.replace("\n", "\r\n")
    if old not in text:
        # Claude Code can still match it, such as by its quotes, to text this
        # check hasn't seen.
        return None
    if tool_input.get("replace_all") is True:
        return text.replace(old, new)
    return text.replace(old, new, 1)
