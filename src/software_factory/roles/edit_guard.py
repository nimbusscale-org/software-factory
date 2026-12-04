"""Refuses a role's edits to the run's acceptance test files.

It doesn't look at the shell, which can still write to them. For the implementer, the
run puts back such a change (FR-68).
"""

from typing import TYPE_CHECKING

from claude_agent_sdk import HookMatcher

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from claude_agent_sdk import HookContext, HookInput, HookJSONOutput
    from claude_agent_sdk.types import HookEvent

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
        path = hook_input["tool_input"].get("file_path")
        if not isinstance(path, str):
            return {}
        file = locked.get(resolved(cwd, path))
        if file is None:
            return {}
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    f"`{file}` is an acceptance test file, which you can't change."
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


def resolved(cwd: Path, path: str) -> Path:
    """The path with its links followed, so another path to the same file matches."""
    return (cwd / path).resolve()
