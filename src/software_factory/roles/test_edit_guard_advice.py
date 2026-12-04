import asyncio
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import PreToolUseHookInput

from software_factory.roles.definition import role_options
from software_factory.roles.edit_guard import edit_guard_hooks
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.implementer import implementer
from software_factory.roles.planner import planner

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


def test_planners_edit_guard_points_to_its_plan_for_a_wrong_test(
    tmp_path: Path,
) -> None:
    definition = planner(fake_issue_tool(()), fake_pull_request_tool(()), [OWNERS_TEST])

    reason = refusal(definition, tmp_path)

    # FR-136.
    assert f"`{OWNERS_TEST}` is an acceptance test file" in reason
    # Bug: the planner's refusal named the implementer's `wrong_acceptance_tests`
    # field, which the planner's result doesn't have.
    assert "`approach`" in reason
    assert "wrong_acceptance_tests" not in reason


def test_implementers_edit_guard_points_to_its_result_for_a_wrong_test(
    tmp_path: Path,
) -> None:
    reason = refusal(implementer([OWNERS_TEST]), tmp_path)

    # FR-68.
    assert f"`{OWNERS_TEST}` is an acceptance test file" in reason
    # FR-69: a test the implementer thinks is wrong goes in its result.
    assert "`wrong_acceptance_tests`" in reason


def test_edit_guard_refuses_a_role_with_acceptance_tests_and_no_advice(
    tmp_path: Path,
) -> None:
    # FR-69, FR-136: a role that can't change an acceptance test is told what to do
    # about one it thinks is wrong.
    with pytest.raises(ValueError, match="needs advice on a wrong test"):
        edit_guard_hooks([OWNERS_TEST], tmp_path, "")
