import json
from typing import TYPE_CHECKING

import pytest

from software_factory.test_ask_before_merge import FakeGitHub, asked, run_hook

if TYPE_CHECKING:
    from pathlib import Path


def before_by_a_subagent(tmp_path: Path, command: str) -> str:
    """What the hook prints before a general-purpose subagent runs `command`, on GitHub
    with PR 77, which changes no protected file."""
    github = FakeGitHub(tmp_path)
    github.add_pr(77, ["src/app.py"])
    tool_call = {
        "hook_event_name": "PreToolUse",
        "cwd": str(github.checkout),
        "permission_mode": "auto",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "agent_id": "a1b2c3",
        "agent_type": "general-purpose",
    }
    return run_hook(github, json.dumps(tool_call))


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge $PR --disable-auto",
        "gh pr merge $(gh pr view --json number -q .number) --disable-auto",
        "gh pr merge `cat pr.txt` --disable-auto",
        "gh pr merge $PR 2> $(mktemp) --disable-auto",
        "echo 77 | xargs gh pr merge --disable-auto",
        "bash -c 'gh pr merge 77'",
        "gh pr merge 77 && echo 'no closing quote",
    ],
)
def test_asks_about_a_subagents_command_that_may_not_merge(
    tmp_path: Path, command: str
) -> None:
    printed = before_by_a_subagent(tmp_path, command)

    # FR-664-3.
    assert "can't tell" in asked(printed)


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge 77 --disable-auto=true",
        "rg gh pr merge",
        "command -v gh pr merge",
        "echo $(date) gh pr merge 77",
        "gh pr merge 77 2> $(mktemp) --disable-auto",
    ],
)
def test_prints_nothing_for_a_subagents_command_that_merges_nothing(
    tmp_path: Path, command: str
) -> None:
    # Bug: a subagent's command that merges nothing was refused as a merge.
    assert not before_by_a_subagent(tmp_path, command)


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge 77 --body --help",
        "gh pr merge 77 --disable-auto=false",
        "gh pr merge $(gh pr view --json number -q .number) --squash",
        "gh pr merge `cat pr.txt` --squash; gh pr merge 77 --disable-auto",
        "echo $(gh pr merge $(echo 77) --squash) --help",
        "NOW=$(date) gh pr merge 77",
        "(cd . && gh pr merge 77) --help",
    ],
)
def test_refuses_a_subagents_merge_next_to_words_that_are_not_its_own(
    tmp_path: Path, command: str
) -> None:
    output = json.loads(before_by_a_subagent(tmp_path, command))["hookSpecificOutput"]

    # FR-812-1.
    assert output["permissionDecision"] == "deny"
