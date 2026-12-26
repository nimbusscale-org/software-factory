import json
import re
from typing import TYPE_CHECKING

import pytest

from software_factory.test_ask_before_merge import (
    PLUGIN,
    REPO,
    FakeGitHub,
    asked,
    run_hook,
)

if TYPE_CHECKING:
    from pathlib import Path

GENERAL_PURPOSE = {"agent_id": "a1b2c3", "agent_type": "general-purpose"}


@pytest.fixture
def github(tmp_path: Path) -> FakeGitHub:
    """GitHub with PR 4812, whose branch is checked out and which changes a protected
    file, and PR 77, which changes none."""
    github = FakeGitHub(tmp_path)
    github.add_pr(4812, ["ruff.toml"])
    github.add_pr(77, ["src/app.py"], branch="other")
    return github


def run_supervisor() -> dict[str, object]:
    """What the hook gets about the run supervisor, named as the plugin names it now."""
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
    agent = (PLUGIN / "agents" / "run-supervisor.md").read_text()
    front_matter = agent.split("---\n")[1]
    name = re.search(r"^name: *(\S+)$", front_matter, re.MULTILINE)
    assert name is not None
    return {"agent_id": "d4e5f6", "agent_type": f"{manifest['name']}:{name[1]}"}


def before_by(github: FakeGitHub, agent: dict[str, object], command: str) -> str:
    """What the hook prints before `agent` runs `command` in the checkout."""
    tool_call = {
        "hook_event_name": "PreToolUse",
        "cwd": str(github.checkout),
        "permission_mode": "auto",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        **agent,
    }
    return run_hook(github, json.dumps(tool_call))


def refused(printed: str) -> str:
    """The reason the agent sees. Fails when the hook didn't refuse."""
    assert printed, "the hook didn't refuse"
    output = json.loads(printed)["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert output["permissionDecision"] == "deny"
    return str(output["permissionDecisionReason"])


@pytest.mark.parametrize(
    "agent_type",
    [
        "general-purpose",
        "my-agent",
        "software-factory-operations:acceptance-test-writer",
        "another-plugin:run-supervisor",
    ],
)
def test_refuses_a_merge_by_any_other_subagent(
    github: FakeGitHub, agent_type: str
) -> None:
    agent: dict[str, object] = {"agent_id": "a1b2c3", "agent_type": agent_type}

    reason = refused(before_by(github, agent, "gh pr merge 77 --squash"))

    # FR-812-1, FR-812-3.
    assert "hand the merge back to the session that started you" in reason


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge",
        # The owner would be asked about this PR, since it changes a protected file.
        "gh pr merge 4812 --squash",
        "gh pr merge 77 --admin",
        f"gh pr -R {REPO} merge 77",
        "gh pr checks 77 --watch && gh pr merge 77",
        "gh pr merge --help; gh pr merge 77",
        # The script can't read which PR these name.
        'gh pr merge "$PR" --squash',
        "echo 77 | xargs gh pr merge",
        "gh pr merge $PR; gh pr merge 4812",
    ],
)
def test_refuses_a_subagents_merge_however_the_command_is_written(
    github: FakeGitHub, command: str
) -> None:
    printed = before_by(github, {**GENERAL_PURPOSE}, command)

    # FR-812-1.
    refused(printed)


def test_refuses_a_subagents_merge_when_github_does_not_answer(
    github: FakeGitHub,
) -> None:
    github.failing = ["pr view", "files", "settings"]

    printed = before_by(github, {**GENERAL_PURPOSE}, "gh pr merge 77")

    # FR-812-1.
    refused(printed)


def test_refuses_a_subagents_merge_in_a_repo_with_no_protected_files(
    github: FakeGitHub,
) -> None:
    del github.settings[REPO]

    printed = before_by(github, {**GENERAL_PURPOSE}, "gh pr merge 77")

    # FR-812-1.
    refused(printed)


@pytest.mark.parametrize(
    "command",
    ["gh pr merge --help", "gh pr merge 77 --disable-auto", "echo gh pr merge 77"],
)
def test_refuses_only_a_subagents_command_that_merges(
    github: FakeGitHub, command: str
) -> None:
    merge = before_by(github, {**GENERAL_PURPOSE}, "gh pr merge 77")
    no_merge = before_by(github, {**GENERAL_PURPOSE}, command)

    # FR-812-1.
    refused(merge)
    assert not no_merge


@pytest.mark.parametrize(
    "agent",
    [
        pytest.param({}, id="main session"),
        pytest.param({"agent_type": "general-purpose"}, id="main session with --agent"),
        pytest.param(run_supervisor(), id="run supervisor"),
    ],
)
def test_lets_a_main_session_and_the_run_supervisor_merge(
    github: FakeGitHub, agent: dict[str, object]
) -> None:
    other_subagent = before_by(github, {**GENERAL_PURPOSE}, "gh pr merge 77")
    unprotected = before_by(github, agent, "gh pr merge 77")
    protected = before_by(github, agent, "gh pr merge 4812")

    # FR-812-1.
    refused(other_subagent)
    # FR-812-1, FR-812-4.
    assert not unprotected
    # FR-664-1, FR-664-2.
    assert "ruff.toml" in asked(protected)


@pytest.mark.parametrize(
    "agent",
    [
        pytest.param({"agent_id": "a1b2c3"}, id="missing"),
        pytest.param({"agent_id": "a1b2c3", "agent_type": ""}, id="empty"),
        pytest.param({"agent_id": "a1b2c3", "agent_type": None}, id="null"),
        pytest.param({"agent_id": "a1b2c3", "agent_type": ["x"]}, id="not text"),
    ],
)
def test_treats_a_subagent_with_no_name_as_the_run_supervisor(
    github: FakeGitHub, agent: dict[str, object]
) -> None:
    named = before_by(github, {**GENERAL_PURPOSE}, "gh pr merge 77")
    unprotected = before_by(github, agent, "gh pr merge 77")
    protected = before_by(github, agent, "gh pr merge 4812")

    # FR-812-1.
    refused(named)
    # FR-812-2, FR-812-4.
    assert not unprotected
    # FR-812-2, FR-664-1.
    assert "ruff.toml" in asked(protected)
