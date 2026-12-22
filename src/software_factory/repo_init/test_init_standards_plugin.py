"""Tests of the standards plugin the init script turns on in a project's repo."""

import json
from typing import TYPE_CHECKING

from software_factory.repo_init.conftest import INIT_BRANCH, REPO_ROOT, file_on, init
from software_factory.repo_init.fake_init_github import FakeInitGitHub
from software_factory.repo_init.files import CLAUDE_SETTINGS_FILE

if TYPE_CHECKING:
    from pathlib import Path

STANDARDS_PLUGIN = "software-factory-standards"
MARKETPLACE = "software-factory"


def test_init_turns_on_the_standards_plugin(remote: Path) -> None:
    init(FakeInitGitHub(), remote)

    settings = json.loads(file_on(remote, INIT_BRANCH, CLAUDE_SETTINGS_FILE) or "")
    plugins = settings["enabledPlugins"]
    # FR-50: the plugin's ID is the standards plugin's name in the factory's
    # marketplace.
    assert plugins[f"{STANDARDS_PLUGIN}@{MARKETPLACE}"] is True
    assert f"software-factory@{MARKETPLACE}" not in plugins
    assert MARKETPLACE in settings["extraKnownMarketplaces"]


def test_the_marketplace_has_the_plugin_the_init_script_turns_on() -> None:
    marketplace = json.loads(
        (REPO_ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8")
    )
    entries = {entry["name"]: entry for entry in marketplace["plugins"]}
    manifest = json.loads(
        (REPO_ROOT / "plugins/standards/.claude-plugin/plugin.json").read_text(
            encoding="utf-8"
        )
    )

    # FR-50: the ID the init script writes names a plugin the marketplace has, from
    # the standards plugin's folder.
    assert marketplace["name"] == MARKETPLACE
    assert entries[STANDARDS_PLUGIN]["source"] == "./plugins/standards"
    assert "software-factory" not in entries
    assert manifest["name"] == STANDARDS_PLUGIN
