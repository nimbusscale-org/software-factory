"""Tests of what a project's sessions need to run the factory with the plugins.

That's the operations plugin, its automatic updates and the permission rules that the
init script adds to the project's `.claude/settings.json`.
"""

import json
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.repo_init.conftest import INIT_BRANCH, file_on, init
from software_factory.repo_init.fake_init_github import FakeInitGitHub

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

SETTINGS = ".claude/settings.json"
STANDARDS = "software-factory-standards@software-factory"
OPERATIONS = "software-factory-operations@software-factory"
SOURCE: JsonValue = {"source": "github", "repo": "nimbusscale-org/software-factory"}
MERGE_RULE = "Bash(gh pr merge:*)"
SETTINGS_RULE = "Edit(/.claude/settings.json)"
HOOKS_RULE = "Edit(/.claude/hooks/**)"

SET_UP_BEFORE: dict[str, JsonValue] = {
    "extraKnownMarketplaces": {"software-factory": {"source": SOURCE}},
    "enabledPlugins": {STANDARDS: True},
}
# Each rule the init script adds is here in another list or with other text, and
# neither counts as there.
OWN_RULES: dict[str, JsonValue] = {
    "permissions": {
        "allow": ["Bash(npm test:*)", "Bash(gh pr merge 5)", SETTINGS_RULE],
        "ask": ["Edit(/Makefile)", "Edit(/.claude/hooks/lint.sh)", MERGE_RULE],
        "deny": ["Read(/secrets/**)", HOOKS_RULE],
    },
}
TURNED_OFF: dict[str, JsonValue] = {
    "extraKnownMarketplaces": {
        "software-factory": {"source": SOURCE, "autoUpdate": False}
    },
    "enabledPlugins": {STANDARDS: True, OPERATIONS: False},
}

each_start = pytest.mark.parametrize(
    "start",
    [
        pytest.param(None, id="no settings file"),
        pytest.param(SET_UP_BEFORE, id="only the standards plugin"),
        pytest.param(OWN_RULES, id="rules of its own"),
        pytest.param(TURNED_OFF, id="turned off"),
    ],
)


def push_settings(author: Path, settings: dict[str, JsonValue]) -> None:
    (author / ".claude").mkdir()
    commit_file(author, SETTINGS, json.dumps(settings))
    run_git("push", "--quiet", "origin", "main", cwd=author)


@each_start
def test_init_turns_on_the_operations_plugin(
    remote: Path, author: Path, start: dict[str, JsonValue] | None
) -> None:
    if start is not None:
        push_settings(author, start)

    init(FakeInitGitHub(), remote)

    settings = json.loads(file_on(remote, INIT_BRANCH, SETTINGS) or "{}")
    # FR-689-8.
    assert settings["enabledPlugins"].get(OPERATIONS) is True
    # FR-50.
    assert settings["enabledPlugins"][STANDARDS] is True


@each_start
def test_init_has_the_factorys_plugins_update_automatically(
    remote: Path, author: Path, start: dict[str, JsonValue] | None
) -> None:
    if start is not None:
        push_settings(author, start)

    init(FakeInitGitHub(), remote)

    settings = json.loads(file_on(remote, INIT_BRANCH, SETTINGS) or "{}")
    # FR-689-9.
    marketplace = settings["extraKnownMarketplaces"]["software-factory"]
    assert marketplace == {"source": SOURCE, "autoUpdate": True}


@each_start
def test_init_lets_an_agent_merge_a_pr(
    remote: Path, author: Path, start: dict[str, JsonValue] | None
) -> None:
    if start is not None:
        push_settings(author, start)

    init(FakeInitGitHub(), remote)

    settings = json.loads(file_on(remote, INIT_BRANCH, SETTINGS) or "{}")
    # FR-689-10.
    assert MERGE_RULE in settings.get("permissions", {}).get("allow", [])


@each_start
def test_init_has_claude_code_ask_before_an_edit_to_its_settings_or_hooks(
    remote: Path, author: Path, start: dict[str, JsonValue] | None
) -> None:
    if start is not None:
        push_settings(author, start)

    init(FakeInitGitHub(), remote)

    settings = json.loads(file_on(remote, INIT_BRANCH, SETTINGS) or "{}")
    ask = settings.get("permissions", {}).get("ask", [])
    # FR-689-11.
    assert SETTINGS_RULE in ask
    assert HOOKS_RULE in ask


def test_init_adds_only_the_missing_rules_and_keeps_the_others_in_order(
    remote: Path, author: Path
) -> None:
    own_allow = ["Bash(npm test:*)", MERGE_RULE, "Bash(git status)"]
    own_ask = ["Edit(/Makefile)", HOOKS_RULE, "Edit(/lint.toml)"]
    own_deny = ["Read(/secrets/**)"]
    push_settings(
        author,
        {
            "permissions": {
                "defaultMode": "plan",
                "allow": [*own_allow],
                "ask": [*own_ask],
                "deny": [*own_deny],
            },
            "enabledPlugins": {"other@elsewhere": False},
        },
    )

    init(FakeInitGitHub(), remote)

    settings = json.loads(file_on(remote, INIT_BRANCH, SETTINGS) or "{}")
    permissions = settings["permissions"]
    # FR-689-11.
    assert permissions["ask"].count(SETTINGS_RULE) == 1
    # FR-56: a rule that's already there isn't added twice, and none is moved.
    assert permissions["allow"] == own_allow
    assert [rule for rule in permissions["ask"] if rule != SETTINGS_RULE] == own_ask
    # FR-56.
    assert permissions["deny"] == own_deny
    assert permissions["defaultMode"] == "plan"
    assert settings["enabledPlugins"]["other@elsewhere"] is False
