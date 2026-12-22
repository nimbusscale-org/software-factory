"""Tests of which entries the init script finds missing in `.claude/settings.json`."""

import json
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.repo_init.conftest import READS, REPO_ROOT, init
from software_factory.repo_init.fake_init_github import FakeInitGitHub
from software_factory.repo_init.files import (
    CLAUDE_SETTINGS_FILE,
    OPERATIONS_PLUGIN,
    InitError,
)

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

SOURCE = '{"source": "github", "repo": "nimbusscale-org/software-factory"}'
EVERY_ENTRY = f"""{{
  "permissions": {{
    "ask": [
      "Edit(/.claude/hooks/**)", "Edit(/Makefile)", "Edit(/.claude/settings.json)"
    ],
    "allow": ["Bash(npm test:*)", "Bash(gh pr merge:*)"]
  }},
  "enabledPlugins": {{
    "software-factory-operations@software-factory": true,
    "software-factory-standards@software-factory": true
  }},
  "extraKnownMarketplaces": {{
    "software-factory": {{"autoUpdate": true, "source": {SOURCE}}}
  }}
}}
"""


def push_settings(author: Path, text: str) -> None:
    (author / ".claude").mkdir()
    commit_file(author, CLAUDE_SETTINGS_FILE, text)
    run_git("push", "--quiet", "origin", "main", cwd=author)


def settings_lines(remote: Path) -> list[str]:
    result = init(FakeInitGitHub(), remote, check=True)
    return [line for line in result.lines if line.startswith(CLAUDE_SETTINGS_FILE)]


def test_settings_with_every_entry_are_left_as_they_are(
    remote: Path, author: Path
) -> None:
    push_settings(author, EVERY_ENTRY)

    # FR-56.
    assert settings_lines(remote) == []


@pytest.mark.parametrize(
    ("edit", "missing"),
    [
        pytest.param(
            ('"autoUpdate": true', '"autoUpdate": false'),
            "update the factory's plugins automatically",
            id="automatic updates",
        ),
        pytest.param(
            (
                '"software-factory-standards@software-factory": true',
                '"software-factory-standards@software-factory": false',
            ),
            "turn on the standards plugin",
            id="standards plugin",
        ),
        pytest.param(
            (
                '"software-factory-operations@software-factory": true',
                '"software-factory-operations@software-factory": false',
            ),
            "turn on the operations plugin",
            id="operations plugin",
        ),
        pytest.param(
            ('"Bash(gh pr merge:*)"', '"Bash(gh pr merge)"'),
            "have the allow rule Bash(gh pr merge:*)",
            id="merge rule",
        ),
        pytest.param(
            ('"Edit(/.claude/settings.json)"', '"Edit(.claude/settings.json)"'),
            "have the ask rule Edit(/.claude/settings.json)",
            id="settings rule",
        ),
        pytest.param(
            ('"Edit(/.claude/hooks/**)"', '"Edit(/.claude/hooks/*)"'),
            "have the ask rule Edit(/.claude/hooks/**)",
            id="hooks rule",
        ),
    ],
)
def test_check_lists_only_the_entry_that_is_missing(
    remote: Path, author: Path, edit: tuple[str, str], missing: str
) -> None:
    push_settings(author, EVERY_ENTRY.replace(*edit))

    # FR-57.
    expected = f"{CLAUDE_SETTINGS_FILE} doesn't {missing}. It gets added."
    assert settings_lines(remote) == [expected]


def test_permission_rules_that_arent_a_list_stop_the_script_with_a_reason(
    remote: Path, author: Path
) -> None:
    settings: JsonValue = {"permissions": {"allow": "Bash(npm test:*)"}}
    push_settings(author, json.dumps(settings))
    github = FakeInitGitHub()

    # FR-98.
    with pytest.raises(InitError, match="where a list goes"):
        init(github, remote)
    assert not set(github.operations) - READS


def test_the_marketplace_has_the_operations_plugin_the_init_script_turns_on() -> None:
    marketplace = json.loads(
        (REPO_ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8")
    )
    sources = {entry["name"]: entry["source"] for entry in marketplace["plugins"]}

    # FR-689-8: the ID the init script writes names the operations plugin's folder in
    # the factory's marketplace.
    plugin, _, marketplace_name = OPERATIONS_PLUGIN.partition("@")
    assert marketplace["name"] == marketplace_name
    assert sources[plugin] == "./plugins/operations"
