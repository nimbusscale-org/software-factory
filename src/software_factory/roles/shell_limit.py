"""Keeps a role's shell to the commands its `Bash(...)` permission rules allow.

Claude Code runs a built-in set of read-only commands, such as `cat`, `ls` and
`git log`, in every permission mode, with no rule that allows them. So a role whose
rules allow only some commands needs a hook that refuses the rest. The hook runs before
Claude Code looks at the rules.
"""

import re
from typing import TYPE_CHECKING

from claude_agent_sdk import HookMatcher

if TYPE_CHECKING:
    from collections.abc import Sequence

    from claude_agent_sdk import HookContext, HookInput, HookJSONOutput
    from claude_agent_sdk.types import HookEvent

BASH_RULE = re.compile(r"^Bash\((?P<command>.+):\*\)$")

# Each character that lets one command line run another command, or write a file.
SHELL_OPERATORS = re.compile(r"[;&|<>()`$\n]")


def allowed_commands(
    tools: Sequence[str], allowed_rules: Sequence[str]
) -> list[str] | None:
    """The commands a role's shell may run, or None when it has no limit to keep.

    None for a role with no shell, or whose rules allow every command.
    """
    if "Bash" not in tools or "Bash" in allowed_rules:
        return None
    return [
        match["command"] for rule in allowed_rules if (match := BASH_RULE.match(rule))
    ]


def runs_only(commands: Sequence[str], command_line: str) -> bool:
    """Whether the command line runs one of the commands, and nothing else."""
    if SHELL_OPERATORS.search(command_line):
        return False
    return any(
        command_line == command or command_line.startswith(f"{command} ")
        for command in commands
    )


def shell_limit_hooks(
    tools: Sequence[str], allowed_rules: Sequence[str]
) -> dict[HookEvent, list[HookMatcher]] | None:
    """The hooks a role starts with, or None when it has no limit to keep."""
    commands = allowed_commands(tools, allowed_rules)
    if commands is None:
        return None
    names = ", ".join(f"`{command}`" for command in commands) or "no command"
    refusal = (
        f"This shell runs only {names}, each on its own, with no shell operator such"
        " as a pipe, `&&` or a redirect."
    )

    async def refuse_other_commands(
        hook_input: HookInput, _tool_use_id: str | None, _context: HookContext
    ) -> HookJSONOutput:
        if hook_input["hook_event_name"] != "PreToolUse":
            return {}
        command_line = hook_input["tool_input"].get("command")
        if isinstance(command_line, str) and runs_only(commands, command_line):
            return {}
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": refusal,
            }
        }

    return {"PreToolUse": [HookMatcher(matcher="Bash", hooks=[refuse_other_commands])]}
