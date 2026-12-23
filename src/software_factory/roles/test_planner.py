import asyncio
from pathlib import Path

import pytest
from claude_agent_sdk import PreToolUseHookInput

from software_factory.roles.definition import role_options
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.planner import PlannerResult, planner, status_mismatch

PLAN_COPY = Path("/plan/copy")
CHECK_DOCS = (
    "python3 /factory/plugins/standards/skills/standards/check_docs.py docs HEAD"
)


def shell_refuses(command: str) -> bool:
    """Whether the planner's hook refuses the command before any rule is read."""
    definition = planner(fake_issue_tool(()), fake_pull_request_tool(()))
    options = role_options(definition, PLAN_COPY, None)
    assert options.hooks is not None
    [matcher] = options.hooks["PreToolUse"]
    [hook] = matcher.hooks
    hook_input = PreToolUseHookInput(
        session_id="session",
        transcript_path="/transcript.jsonl",
        cwd=str(PLAN_COPY),
        hook_event_name="PreToolUse",
        tool_name="Bash",
        tool_input={"command": command},
        tool_use_id="tool-use",
    )
    output = asyncio.run(hook(hook_input, "tool-use", {"signal": None}))
    specific = output.get("hookSpecificOutput")
    return isinstance(specific, dict) and specific.get("permissionDecision") == "deny"


@pytest.mark.parametrize(
    "command",
    [
        "git log --oneline -- docs/technical-spec.md",
        "git show HEAD:docs/functional-spec.md",
        "git blame docs/technical-spec.md",
        "git diff --word-diff -- docs/blueprints/tile-cache.md",
        "git status",
        CHECK_DOCS,
    ],
)
def test_shell_runs_the_git_commands_that_read_and_the_doc_check_script(
    command: str,
) -> None:
    # TR-36.
    assert not shell_refuses(command)


@pytest.mark.parametrize(
    "command",
    [
        # Claude Code runs these read-only commands with no rule that allows them.
        "cat docs/functional-spec.md",
        "ls docs",
        # The planner writes no tests and no code, so it runs neither.
        "make test",
        "uv run pytest",
        # Commands that change the copy, or run other code.
        "git checkout -- docs/functional-spec.md",
        "git diff HEAD > diff.txt",
        "python3 -c 'print(1)'",
        # A command that changes nothing, but that no rule of the planner's allows.
        "gh api --help",
    ],
)
def test_shell_refuses_every_other_command(command: str) -> None:
    # TR-36.
    assert shell_refuses(command)


def test_questions_that_are_all_blank_abort_the_job() -> None:
    result = PlannerResult(
        status="questions", reason="", questions=["", "  "], decisions=[], answers=[]
    )

    # Bug: a result whose only question was blank ended the plan command with nothing
    # for the owner to answer.
    assert status_mismatch(result) is not None


def test_prompt_runs_the_doc_check_script_as_its_shell_allows() -> None:
    prompt = planner(fake_issue_tool(()), fake_pull_request_tool(())).prompt

    # TR-36.
    assert f"`{CHECK_DOCS}`" in prompt
    assert not shell_refuses(CHECK_DOCS)
