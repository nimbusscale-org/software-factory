import asyncio
from pathlib import Path

import pytest
from claude_agent_sdk import PreToolUseHookInput

from software_factory.roles.decision_reviewer import (
    DecisionReviewerResult,
    decision_reviewer,
)
from software_factory.roles.definition import OPUS, RoleDefinition, role_options
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.quality_reviewer import UNCOMMITTED_CHANGES

REVIEW_COPY = Path("/review/copy")
RUBRIC_FILE = Path(__file__).parent.parent / "prompts" / "review-rubric.md"


def a_decision_reviewer() -> RoleDefinition[DecisionReviewerResult]:
    return decision_reviewer(UNCOMMITTED_CHANGES, fake_issue_tool(()))


def shell_refuses(command: str) -> bool:
    """Whether the decision reviewer's hook refuses the command before any rule is
    read."""
    options = role_options(a_decision_reviewer(), REVIEW_COPY, None)
    assert options.hooks is not None
    [matcher] = options.hooks["PreToolUse"]
    [hook] = matcher.hooks
    hook_input = PreToolUseHookInput(
        session_id="session",
        transcript_path="/transcript.jsonl",
        cwd=str(REVIEW_COPY),
        hook_event_name="PreToolUse",
        tool_name="Bash",
        tool_input={"command": command},
        tool_use_id="tool-use",
    )
    output = asyncio.run(hook(hook_input, "tool-use", {"signal": None}))
    specific = output.get("hookSpecificOutput")
    return isinstance(specific, dict) and specific.get("permissionDecision") == "deny"


@pytest.mark.parametrize(
    "command", ["git diff HEAD", "git diff --word-diff HEAD -- src/tiles.py"]
)
def test_shell_runs_git_diff(command: str) -> None:
    # TR-36.
    assert not shell_refuses(command)


@pytest.mark.parametrize(
    "command",
    [
        # Claude Code runs these read-only commands with no rule that allows them.
        "cat docs/functional-spec.md",
        "git log",
        # An allowed command joined to another by a shell operator.
        "git diff HEAD | cat",
        "git diff HEAD && make test",
        "python3 -c 'print(1)'",
    ],
)
def test_shell_refuses_every_other_command(command: str) -> None:
    # TR-36, TR-590-1.
    assert shell_refuses(command)


def test_prompt_ends_with_the_review_rubric() -> None:
    prompt = a_decision_reviewer().prompt
    rubric = RUBRIC_FILE.read_text(encoding="utf-8")

    # TD-34.
    assert prompt.endswith(rubric[rubric.index("# Review rubric\n") :])
    # TR-464-1.
    assert "<!--" not in prompt


def test_uses_opus_at_high_effort_with_the_five_minute_prompt_cache() -> None:
    options = role_options(a_decision_reviewer(), REVIEW_COPY, None)

    # AD-8.
    assert options.model == OPUS
    # AD-518-1.
    assert options.effort == "high"
    # TD-410-1: the workflow doesn't resume it.
    assert options.env["CLAUDE_CODE_PROMPT_CACHE_TTL"] == "5m"


def reviewer_result(status: str) -> DecisionReviewerResult:
    return DecisionReviewerResult.model_validate(
        {
            "status": status,
            "reason": "The issue tool answered with an error.",
            "findings": [],
            "dropped": [],
        }
    )


def test_stopped_result_aborts_the_job_and_says_why() -> None:
    reason = a_decision_reviewer().aborts_job(reviewer_result("stopped"))

    # TR-31.
    assert reason is not None
    assert "The issue tool answered with an error." in reason


def test_done_result_doesnt_abort_the_job() -> None:
    # TR-31.
    assert a_decision_reviewer().aborts_job(reviewer_result("done")) is None
