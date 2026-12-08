import asyncio
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import PreToolUseHookInput

from software_factory.roles.definition import role_options
from software_factory.roles.implementer import implementer

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

PYTHON_FILE = "tests/test_tiles.py"
PYTHON = """\
# Checks the tiles.
def test_tiles():
    # FR-3.
    assert "Tiles" in open("TILES.md").read()
"""
SHELL_FILE = "tests/needs_tiles.sh"
SHELL = "# Checks the tiles.\ntest -f TILES.md\n"


def refusal(cwd: Path, tool_name: str, tool_input: dict[str, JsonValue]) -> str | None:
    """The reason the implementer's edit guard gives when it refuses the call, or None
    when it lets the call through. The run's acceptance test files are PYTHON_FILE and
    SHELL_FILE, as `cwd` holds them."""
    for file, text in ((PYTHON_FILE, PYTHON), (SHELL_FILE, SHELL)):
        (cwd / file).parent.mkdir(parents=True, exist_ok=True)
        (cwd / file).write_text(text)
    options = role_options(implementer([PYTHON_FILE, SHELL_FILE]), cwd, None)
    hook_input = PreToolUseHookInput(
        session_id="session",
        transcript_path="/transcript.jsonl",
        cwd=str(cwd),
        hook_event_name="PreToolUse",
        tool_name=tool_name,
        tool_input=tool_input,
        tool_use_id="tool-use",
    )
    for matcher in (options.hooks or {}).get("PreToolUse", []):
        if matcher.matcher is None or tool_name not in matcher.matcher.split("|"):
            continue
        for hook in matcher.hooks:
            output = asyncio.run(hook(hook_input, "tool-use", {"signal": None}))
            specific = output.get("hookSpecificOutput")
            if isinstance(specific, dict) and specific["permissionDecision"] == "deny":
                return str(specific["permissionDecisionReason"])
    return None


def edit(cwd: Path, file: str, old: str, new: str) -> dict[str, JsonValue]:
    return {
        "file_path": str(cwd / file),
        "old_string": old,
        "new_string": new,
        "replace_all": False,
    }


@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param("    # FR-3.", "    # FR-26.", id="changed-comment"),
        pytest.param("def test", "# FR-26.\ndef test", id="added-comment"),
        pytest.param("# Checks the tiles.\n", "", id="removed-comment"),
    ],
)
def test_edit_guard_lets_through_an_edit_of_only_comment_lines(
    tmp_path: Path, old: str, new: str
) -> None:
    reason = refusal(tmp_path, "Edit", edit(tmp_path, PYTHON_FILE, old, new))

    # FR-597-1: the edit guard refuses only an edit the factory would put back.
    assert reason is None


@pytest.mark.parametrize(
    ("file", "old", "new"),
    [
        pytest.param(PYTHON_FILE, '"Tiles" in', '"Tile" in', id="changed-assert"),
        pytest.param(
            PYTHON_FILE,
            '    assert "Tiles"',
            '    # assert "Tiles"',
            id="commented-out",
        ),
        pytest.param(PYTHON_FILE, "def test", "\ndef test", id="added-blank-line"),
        pytest.param(
            SHELL_FILE, "Checks the tiles", "Checks the file", id="language-not-listed"
        ),
    ],
)
def test_edit_guard_refuses_an_edit_of_a_line_that_is_not_a_comment_line(
    tmp_path: Path, file: str, old: str, new: str
) -> None:
    reason = refusal(tmp_path, "Edit", edit(tmp_path, file, old, new))

    # FR-597-1: the edit guard refuses an edit the factory would put back, and says
    # only the comment lines can change.
    assert reason is not None
    assert "comment" in reason


def test_edit_guard_lets_through_a_write_that_changes_only_comment_lines(
    tmp_path: Path,
) -> None:
    content = PYTHON.replace("# FR-3.", "# FR-26.")
    write: dict[str, JsonValue] = {
        "file_path": str(tmp_path / PYTHON_FILE),
        "content": content,
    }

    reason = refusal(tmp_path, "Write", write)

    # FR-597-1: the edit guard refuses only an edit the factory would put back.
    assert reason is None


def test_edit_guard_refuses_a_write_that_changes_a_line_that_is_not_a_comment_line(
    tmp_path: Path,
) -> None:
    content = PYTHON.replace("# FR-3.", "# FR-26.").replace('"Tiles" in', '"Tile" in')
    write: dict[str, JsonValue] = {
        "file_path": str(tmp_path / PYTHON_FILE),
        "content": content,
    }

    reason = refusal(tmp_path, "Write", write)

    # FR-597-1: the edit guard refuses an edit the factory would put back, and says
    # only the comment lines can change.
    assert reason is not None
    assert "comment" in reason
