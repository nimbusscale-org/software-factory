import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import PreToolUseHookInput

from software_factory.roles.definition import role_options
from software_factory.roles.doc_reviewer import (
    DocReviewerResult,
    doc_reviewer,
)
from software_factory.roles.quality_reviewer import UNCOMMITTED_CHANGES

if TYPE_CHECKING:
    from pydantic import JsonValue

REVIEW_COPY = Path("/review/copy")
RUBRIC_FILE = Path(__file__).parent.parent / "prompts" / "review-rubric.md"
CHECK_DOCS = "python3 /factory/plugin/skills/standards/check_docs.py docs HEAD"


def shell_refuses(command: str) -> bool:
    """Whether the doc reviewer's hook refuses the command before any rule is read."""
    options = role_options(
        doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False), REVIEW_COPY, None
    )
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


def test_rules_allow_git_diff_and_the_doc_check_script() -> None:
    options = role_options(
        doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False), REVIEW_COPY, None
    )
    rules = [rule for rule in options.allowed_tools if rule.startswith("Bash")]

    # TR-36.
    assert rules == [
        "Bash(git diff:*)",
        "Bash(python3 /factory/plugin/skills/standards/check_docs.py:*)",
    ]


@pytest.mark.parametrize(
    "command",
    [
        "git diff HEAD",
        "git diff --word-diff HEAD -- docs/technical-spec.md",
        CHECK_DOCS,
    ],
)
def test_shell_runs_git_diff_and_the_doc_check_script(command: str) -> None:
    # TR-36.
    assert not shell_refuses(command)


@pytest.mark.parametrize(
    "command",
    [
        # Claude Code runs these read-only commands with no rule that allows them.
        "cat docs/functional-spec.md",
        "ls docs",
        "git log",
        # Allowed commands joined to another by a shell operator, and commands that only
        # start like an allowed one.
        "git diff HEAD | cat",
        "git diff HEAD && git log",
        "git diff HEAD > diff.txt",
        "git diff $(git log -1 --format=%H)",
        "git diffx",
        "python3 -c 'print(1)'",
    ],
)
def test_shell_refuses_every_other_command(command: str) -> None:
    # TR-36.
    assert shell_refuses(command)


def test_prompt_ends_with_the_review_rubric() -> None:
    prompt = doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False).prompt
    rubric = RUBRIC_FILE.read_text(encoding="utf-8")

    # TD-34.
    assert prompt.endswith(rubric[rubric.index("# Review rubric\n") :])
    assert "review-rubric.md" not in prompt
    # TD-34: the prompt leaves out the rubric's top comment.
    assert "<!--" not in prompt


def test_prompt_runs_the_doc_check_script_as_its_shell_allows() -> None:
    prompt = doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False).prompt

    # TR-36.
    assert f"\n{CHECK_DOCS}\n" in prompt
    assert not shell_refuses(CHECK_DOCS)


def test_has_no_tool_that_edits() -> None:
    tools = doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False).tools

    # TR-36.
    assert not {"Edit", "Write", "NotebookEdit"} & set(tools)


def test_every_field_of_the_result_schema_is_required() -> None:
    schema = DocReviewerResult.model_json_schema()
    models: list[dict[str, JsonValue]] = [schema, *schema["$defs"].values()]

    for model in models:
        properties = model["properties"]
        assert isinstance(properties, dict)
        # CS-8.
        assert model["required"] == list(properties), model["title"]


def reviewer_result(status: str) -> DocReviewerResult:
    return DocReviewerResult.model_validate(
        {
            "status": status,
            "reason": "The doc check script failed to run: no python3.",
            "findings": [],
            "mismatches": [],
            "to_check": [],
            "questions": [],
            "dropped": [],
        }
    )


def test_stopped_result_aborts_the_job_and_says_why() -> None:
    reason = doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False).aborts_job(
        reviewer_result("stopped")
    )

    # TR-31.
    assert reason is not None
    assert "The doc check script failed to run: no python3." in reason


def test_done_result_doesnt_abort_the_job() -> None:
    reason = doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False).aborts_job(
        reviewer_result("done")
    )

    # TR-31.
    assert reason is None
