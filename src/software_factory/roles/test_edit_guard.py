import asyncio
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import PreToolUseHookInput

from software_factory.roles.definition import role_options
from software_factory.roles.implementer import implementer

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.definition import ResultModel, RoleDefinition

OWNERS_TEST = "tests/test_owner.py"


def refusal[ResultT: ResultModel](
    definition: RoleDefinition[ResultT], cwd: Path
) -> str:
    """The reason the role's edit guard gives when it refuses an Edit of the test."""
    reason = denial(definition, cwd, {"file_path": OWNERS_TEST})
    if reason is None:
        message = "No hook refused the edit."
        raise AssertionError(message)
    return reason


def denial[ResultT: ResultModel](
    definition: RoleDefinition[ResultT], cwd: Path, tool_input: dict[str, JsonValue]
) -> str | None:
    """The reason the role's edit guard gives when it refuses the Edit, or None when
    it lets the Edit through."""
    options = role_options(definition, cwd, None)
    hook_input = PreToolUseHookInput(
        session_id="session",
        transcript_path="/transcript.jsonl",
        cwd=str(cwd),
        hook_event_name="PreToolUse",
        tool_name="Edit",
        tool_input=tool_input,
        tool_use_id="tool-use",
    )
    for matcher in (options.hooks or {}).get("PreToolUse", []):
        if matcher.matcher is None or "Edit" not in matcher.matcher.split("|"):
            continue
        for hook in matcher.hooks:
            output = asyncio.run(hook(hook_input, "tool-use", {"signal": None}))
            specific = output.get("hookSpecificOutput")
            if isinstance(specific, dict) and specific["permissionDecision"] == "deny":
                return str(specific["permissionDecisionReason"])
    return None


def test_implementers_edit_guard_points_to_its_result_for_a_wrong_test(
    tmp_path: Path,
) -> None:
    reason = refusal(implementer([OWNERS_TEST]), tmp_path)

    # FR-597-1.
    assert f"`{OWNERS_TEST}` is an acceptance test file" in reason
    # FR-69: a test the implementer thinks is wrong goes in its result.
    assert "`wrong_acceptance_tests`" in reason


@pytest.mark.parametrize(
    ("old", "new", "outcome"),
    [
        pytest.param(
            "# FR-3.\n    assert", "# FR-26.\n    assert", "let through", id="comment"
        ),
        pytest.param("x == 1\n", "True\n", "refused", id="code"),
    ],
)
def test_edit_guard_reads_an_edit_of_a_file_with_crlf_line_endings(
    tmp_path: Path, old: str, new: str, outcome: str
) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / OWNERS_TEST).write_bytes(
        b"def test_a():\r\n    # FR-3.\r\n    assert x == 1\r\n"
    )
    edit: dict[str, JsonValue] = {
        "file_path": OWNERS_TEST,
        "old_string": old,
        "new_string": new,
    }

    reason = denial(implementer([OWNERS_TEST]), tmp_path, edit)

    # FR-597-1: the edit guard refuses only an edit the factory would put back.
    assert ("let through" if reason is None else "refused") == outcome
