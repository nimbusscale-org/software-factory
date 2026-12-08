import asyncio
from typing import TYPE_CHECKING

from claude_agent_sdk import PreToolUseHookInput

from software_factory.roles.definition import role_options
from software_factory.roles.implementer import implementer

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.roles.definition import ResultModel, RoleDefinition

OWNERS_TEST = "tests/test_owner.py"


def refusal[ResultT: ResultModel](
    definition: RoleDefinition[ResultT], cwd: Path
) -> str:
    """The reason the role's edit guard gives when it refuses an Edit of the test."""
    options = role_options(definition, cwd, None)
    hook_input = PreToolUseHookInput(
        session_id="session",
        transcript_path="/transcript.jsonl",
        cwd=str(cwd),
        hook_event_name="PreToolUse",
        tool_name="Edit",
        tool_input={"file_path": OWNERS_TEST},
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
    message = "No hook refused the edit."
    raise AssertionError(message)


def test_implementers_edit_guard_points_to_its_result_for_a_wrong_test(
    tmp_path: Path,
) -> None:
    reason = refusal(implementer([OWNERS_TEST]), tmp_path)

    # FR-597-1.
    assert f"`{OWNERS_TEST}` is an acceptance test file" in reason
    # FR-69: a test the implementer thinks is wrong goes in its result.
    assert "`wrong_acceptance_tests`" in reason
