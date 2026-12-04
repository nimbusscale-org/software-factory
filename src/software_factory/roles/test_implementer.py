import asyncio
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import PreToolUseHookInput

from software_factory.roles.definition import OPUS, role_options
from software_factory.roles.implementer import IMPLEMENTER, implementer

if TYPE_CHECKING:
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions

ACCEPTANCE_TEST_FILES = ("tests/test_deal.py", "tests/test_[ab].py")


def refused(options: ClaudeAgentOptions, tool: str, file_path: str) -> bool:
    """Whether a hook of the role's refuses the tool call on `file_path`."""
    hook_input = PreToolUseHookInput(
        session_id="session",
        transcript_path="/transcript.jsonl",
        cwd=str(options.cwd),
        hook_event_name="PreToolUse",
        tool_name=tool,
        tool_input={"file_path": file_path, "content": "Changed\n"},
        tool_use_id="tool-use",
    )
    for matcher in (options.hooks or {}).get("PreToolUse", []):
        if matcher.matcher is not None and tool not in matcher.matcher.split("|"):
            continue
        for hook in matcher.hooks:
            output = asyncio.run(hook(hook_input, "tool-use", {"signal": None}))
            specific = output.get("hookSpecificOutput")
            if isinstance(specific, dict) and specific["permissionDecision"] == "deny":
                return True
    return False


@pytest.mark.parametrize("tool", ["Edit", "Write"])
@pytest.mark.parametrize(
    "file_path",
    [
        "tests/test_deal.py",
        "tests/test_[ab].py",
        "./tests/../tests/test_deal.py",
        "{cwd}/tests/test_deal.py",
        "{cwd}/link_to_deal.py",
    ],
)
def test_edit_guard_refuses_edits_to_an_acceptance_test_file(
    tmp_path: Path, tool: str, file_path: str
) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_deal.py").write_text("def test_deal(): ...\n")
    (tmp_path / "link_to_deal.py").symlink_to(tmp_path / "tests" / "test_deal.py")
    options = role_options(implementer(ACCEPTANCE_TEST_FILES), tmp_path, None)

    # FR-68: the edit guard refuses Edit and Write on an acceptance test file.
    assert refused(options, tool, file_path.format(cwd=tmp_path))


@pytest.mark.parametrize(
    "file_path", ["src/deal.py", "tests/test_a.py", "tests/test_deal.py.orig"]
)
def test_edit_guard_lets_the_implementer_edit_other_files(
    tmp_path: Path, file_path: str
) -> None:
    options = role_options(implementer(ACCEPTANCE_TEST_FILES), tmp_path, None)

    # FR-68: the edit guard refuses only the acceptance test files.
    assert not refused(options, "Edit", file_path)
    assert not refused(options, "Write", file_path)


def test_implementer_of_a_run_with_no_acceptance_tests_has_no_edit_guard(
    tmp_path: Path,
) -> None:
    options = role_options(implementer(()), tmp_path, None)

    # FR-68: a run with no acceptance tests has no edit guard.
    assert options.hooks is None
    assert implementer(()) == IMPLEMENTER


def test_implementer_can_start_only_the_explore_agent_on_opus(tmp_path: Path) -> None:
    options = role_options(IMPLEMENTER, tmp_path, None)
    agents = options.agents or {}

    # TD-35: the implementer can start the explore agent, which only searches.
    assert list(agents) == ["explore"]
    assert "Agent" in (options.tools or [])
    assert "Agent(explore)" in options.allowed_tools
    assert agents["explore"].tools == ["Read", "Glob", "Grep"]
    # TD-35: Claude Code's own agents are off, and an agent can't be left running in
    # the background when the implementer hands back its result.
    assert options.env["CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS"] == "1"
    assert options.env["CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"] == "1"
    # AD-19.
    assert agents["explore"].model == OPUS


def test_prompt_of_a_run_with_a_plan_says_to_follow_it() -> None:
    prompt = implementer((), has_plan=True).prompt

    # FR-154: the prompt says to follow the plan, and to carry its edits to the specs
    # over to the specs as they stand.
    assert prompt.startswith(IMPLEMENTER.prompt)
    assert "## The issue's plan" in prompt
    assert "Follow it." in prompt
    assert "Make the plan's edits to the specs first" in prompt
    assert "as they stand now" in prompt
    # FR-68: a run with no acceptance tests has no edit guard, plan or not.
    assert implementer((), has_plan=True).acceptance_test_files == ()


def test_prompt_of_a_run_with_a_plan_and_acceptance_tests_has_both_sections() -> None:
    prompt = implementer(ACCEPTANCE_TEST_FILES, has_plan=True).prompt

    # FR-154, FR-69.
    assert "## The issue's plan" in prompt
    assert "## Acceptance tests" in prompt
    assert "- `tests/test_deal.py`\n" in prompt


def test_prompt_names_the_acceptance_test_files_and_how_to_run_them() -> None:
    prompt = implementer(ACCEPTANCE_TEST_FILES).prompt

    # FR-69: the prompt says which files are the acceptance tests, how to run one,
    # that it can't change them, and where to say one is wrong.
    assert prompt.startswith(IMPLEMENTER.prompt)
    assert "- `tests/test_deal.py`\n- `tests/test_[ab].py`\n" in prompt
    assert "`make test FILE=<path>`" in prompt
    assert "You can't change them." in prompt
    assert "`wrong_acceptance_tests`" in prompt
    assert "{{" not in prompt
