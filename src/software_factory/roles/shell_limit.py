"""Keeps a role's shell to the commands its `Bash(...)` permission rules allow.

Claude Code runs a built-in set of read-only commands, such as `cat`, `ls` and
`git log`, in every permission mode, with no rule that allows them. So a role whose
rules allow only some commands needs a hook that refuses the rest. The hook runs before
Claude Code looks at the rules.
"""

import re
import shlex
from typing import TYPE_CHECKING

from claude_agent_sdk import HookMatcher

if TYPE_CHECKING:
    from collections.abc import Sequence

    from claude_agent_sdk import HookContext, HookInput, HookJSONOutput
    from claude_agent_sdk.types import HookEvent

BASH_RULE = re.compile(r"^Bash\((?P<command>.+):\*\)$")

# Each character that lets one command line run another command, or write a file.
SHELL_OPERATORS = re.compile(r"[;&|<>()`$\n]")

# Git's `--output` writes a file, such as the repo's git config, which can name a
# command for a later git command to run. A shorter name is refused too, since many
# git commands read a unique prefix of a long option as the full name.
GIT_OUTPUT = "--output"
SHORTEST_GIT_OUTPUT = "--ou"

# Outside quotes, bash turns a word with one of these characters into other words, such
# as `--{output,x}=f` into `--output=f`, so git would get words the hook never read. A
# backslash outside quotes is one too, since it could hide such a word inside what
# looks like a quoted part.
EXPANDING = frozenset("{}*?[]\\")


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
    if SHELL_OPERATORS.search(command_line) or may_write_with_git(command_line):
        return False
    return any(
        command_line == command or command_line.startswith(f"{command} ")
        for command in commands
    )


def may_write_with_git(command_line: str) -> bool:
    """Whether the command line runs git, and may give it `--output`."""
    if not command_line.startswith("git "):
        return False
    if expands_outside_quotes(command_line):
        return True
    try:
        words = shlex.split(command_line)
    except ValueError:
        return True
    for word in words:
        name = word.split("=", 1)[0]
        if len(name) >= len(SHORTEST_GIT_OUTPUT) and GIT_OUTPUT.startswith(name):
            return True
    return False


def expands_outside_quotes(command_line: str) -> bool:
    """Whether the command line has a character of EXPANDING outside quotes, or a
    quote it never closes."""
    quote = None
    escaped = False
    for character in command_line:
        if escaped:
            escaped = False
        elif quote is None:
            if character in EXPANDING:
                return True
            if character in "'\"":
                quote = character
        elif character == quote:
            quote = None
        elif quote == '"' and character == "\\":
            # Inside double quotes, a backslash keeps the next character, such as a
            # double quote, from ending the quoted part.
            escaped = True
    return quote is not None


def shell_limit_hooks(
    tools: Sequence[str], allowed_rules: Sequence[str]
) -> dict[HookEvent, list[HookMatcher]] | None:
    """The shell limit's hooks, or None when it has no limit to keep."""
    commands = allowed_commands(tools, allowed_rules)
    if commands is None:
        return None
    names = ", ".join(f"`{command}`" for command in commands) or "no command"
    refusal = (
        f"This shell runs only {names}, each on its own, with no shell operator such"
        " as a pipe, `&&` or a redirect. It runs git with no `--output`, and no"
        " backslash, brace or glob character outside quotes."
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
