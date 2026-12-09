"""A Claude Code PreToolUse hook that makes Claude Code ask the owner before a tool call
names one of the project's protected files, in any checkout.

For an Edit, Write, MultiEdit or NotebookEdit, it asks when the file is protected. For a
Bash call, it asks when the command's text names a protected file's file name or a
protected folder's path. A command that changes a protected file without naming it, such
as through a glob or after a `cd`, gets no decision. When it can't read the list or the
tool call, it asks.

Run it with a PreToolUse tool call's JSON on stdin, and CLAUDE_PROJECT_DIR set to the
project's root: python3 tools/hooks/ask-before-protected-file.py. To ask, it prints a
`permissionDecision` of "ask". Its reason names the protected file for a file tool, the
protected names the command holds for a Bash call, or why it can't tell. Otherwise it
prints nothing, so it gives no decision. It always exits with 0.

It uses only the standard library, so it starts fast on every tool call.
"""

import json
import os
import re
import sys
from pathlib import Path

SETTINGS_FILE = "software-factory.toml"
FILE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


class CannotTellError(Exception):
    """The hook can't read the list or the tool call, so it can't tell whether the
    call touches a protected file."""


def protected_paths() -> list[str]:
    # The list comes from the session's own project, not from the checkout the file is
    # in, since a worktree on an old branch could have no list, or a weaker one.
    project = os.environ.get("CLAUDE_PROJECT_DIR")
    if not project:
        raise CannotTellError("CLAUDE_PROJECT_DIR isn't set")
    # Imported here, inside main's try, so a python3 older than 3.11, which has no
    # tomllib, asks instead of exiting with an error that lets the call through.
    import tomllib

    settings_file = Path(project) / SETTINGS_FILE
    try:
        settings = tomllib.loads(settings_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise CannotTellError(f"can't read {settings_file}: {error}") from error
    # A missing table asks too, since the session's checkout could be on a branch from
    # before the project set its list.
    paths = settings.get("protected_files", {}).get("paths")
    if not isinstance(paths, list) or not all(
        isinstance(path, str) and path and not path.startswith("/") for path in paths
    ):
        raise CannotTellError(
            f"`paths` under [protected_files] in {settings_file} is missing or invalid"
        )
    return paths


def is_protected(path: str, paths: list[str]) -> bool:
    """Meets TD-647-1."""
    return any(
        path.startswith(entry) if entry.endswith("/") else path == entry
        for entry in paths
    )


def checkout_root(file: Path) -> Path | None:
    """The root of the git checkout `file` is in, or None when it's in none. A worktree
    or a submodule has a `.git` file where the main checkout has a `.git` folder."""
    for folder in file.parents:
        if (folder / ".git").exists():
            return folder
    return None


def path_in_checkout(file: Path) -> str | None:
    root = checkout_root(file)
    return file.relative_to(root).as_posix() if root else None


def protected_file_named(tool_input: dict[str, object], cwd: str) -> str | None:
    """The protected path an Edit, Write, MultiEdit or NotebookEdit call changes, from
    its checkout's root, or None when the file isn't protected."""
    # A NotebookEdit gives its file in notebook_path, not file_path.
    name = tool_input.get("notebook_path") or tool_input.get("file_path")
    if not isinstance(name, str) or not name:
        raise CannotTellError("the tool call names no file")
    file = Path(os.path.normpath(Path(cwd) / name))
    paths = protected_paths()
    # The file's real path is checked too, so a symlink to a protected file asks.
    for candidate in (file, Path(os.path.realpath(file))):
        path = path_in_checkout(candidate)
        if path is not None and is_protected(path, paths):
            return path
    return None


def protected_names_in(command: str) -> list[str]:
    """Each protected file's file name, and each protected folder's path, that `command`
    names. A name counts only as a whole word, so `mylefthook.yml` doesn't name
    `lefthook.yml`."""
    names = {
        entry.rstrip("/") if entry.endswith("/") else entry.rsplit("/", 1)[-1]
        for entry in protected_paths()
    }
    return sorted(
        name
        for name in names
        if re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w.-])", command)
    )


def reason(tool_call: dict[str, object]) -> str | None:
    """Why the owner is asked about `tool_call`, or None when the hook gives no
    decision."""
    tool_name = tool_call.get("tool_name")
    tool_input = tool_call.get("tool_input")
    if tool_name not in (*FILE_TOOLS, "Bash"):
        return None
    if not isinstance(tool_input, dict):
        raise CannotTellError("the tool call has no tool_input")
    if tool_name == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            raise CannotTellError("the Bash call has no command")
        names = protected_names_in(command)
        if not names:
            return None
        return (
            f"The command names protected files or folders of this project: "
            f"{', '.join(names)}. They're listed under [protected_files] in"
            f" {SETTINGS_FILE}."
        )
    cwd = tool_call.get("cwd")
    path = protected_file_named(
        tool_input, cwd if isinstance(cwd, str) else str(Path.cwd())
    )
    if path is None:
        return None
    return (
        f"{path} is a protected file of this project, listed under [protected_files] in"
        f" {SETTINGS_FILE}."
    )


def ask(why: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "ask",
                    "permissionDecisionReason": why,
                }
            }
        )
    )


def main() -> None:
    # Any error asks, so a broken hook never lets a change through without a prompt.
    try:
        tool_call = json.loads(sys.stdin.read())
        if not isinstance(tool_call, dict):
            raise CannotTellError("the tool call isn't a JSON object")
        why = reason(tool_call)
    except Exception as error:
        why = (
            "The protected-file hook can't tell whether this call touches a protected"
            f" file: {error}"
        )
    if why is not None:
        ask(why)


if __name__ == "__main__":
    main()
