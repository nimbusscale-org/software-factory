"""The files the init script adds or changes in a project's repo."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.loop.contract import SPECS
from software_factory.loop.settings import SETTINGS_FILE
from software_factory.repo_init.checks_workflow import (
    CHECKS_WORKFLOW,
    CHECKS_WORKFLOW_FILE,
)
from software_factory.repo_init.delete_branches_workflow import (
    DELETE_BRANCHES_WORKFLOW,
    DELETE_BRANCHES_WORKFLOW_FILE,
)
from software_factory.repo_init.deploy_workflow import (
    DEPLOY_WORKFLOW_FILE,
    deploy_workflow,
)
from software_factory.repo_init.json_text import with_value

if TYPE_CHECKING:
    from pydantic import JsonValue

CLAUDE_SETTINGS_FILE = ".claude/settings.json"
WORKFLOW_FILE = ".github/workflows/add-to-board.yml"
MAKEFILE = "Makefile"

MARKETPLACE = "software-factory"
STANDARDS_PLUGIN = "software-factory-standards@software-factory"
OPERATIONS_PLUGIN = "software-factory-operations@software-factory"
MARKETPLACE_SOURCE: JsonValue = {
    "source": "github",
    "repo": "nimbusscale-org/software-factory",
}
# Each plugin's ID, with words that follow "doesn't" in the line for the owner.
PLUGINS = {
    # Meets FR-50.
    STANDARDS_PLUGIN: "turn on the standards plugin",
    # Meets FR-689-8.
    OPERATIONS_PLUGIN: "turn on the operations plugin",
}
PERMISSION_RULES = {
    # Meets FR-689-10.
    "allow": ["Bash(gh pr merge:*)"],
    # Meets FR-689-11.
    "ask": ["Edit(/.claude/settings.json)", "Edit(/.claude/hooks/**)"],
}

# Meets FR-51. A GitHub Actions workflow in each repo, not the board's built-in
# "Auto-add to project" workflow. On GitHub Free (AD-17), a board gets one of those,
# and each adds the issues of one repo, so on one board across repos only one repo's
# issues would be added. A paid plan allows 5, set by hand. The Action costs nothing
# and is committed code, which fits the board being set up by code (TD-30).
#
# It writes to the board with a GitHub App's token, which it makes on each GitHub
# Actions run from the App's client ID and private key. So the token expires within an
# hour, and no personal token gets copied into the repos. board/manual-settings.md
# says how the App and its ID and key are set up.
#
# BOARD_URL is replaced with the board's.
WORKFLOW = """\
# Adds each new issue in this repo to the software factory's board. The factory's init
# script writes this file, and writes it again when it differs.
name: Add to board

on:
  issues:
    types: [opened]

permissions: {}

jobs:
  add-to-board:
    runs-on: ubuntu-latest
    steps:
      - id: token
        uses: actions/create-github-app-token@v3
        with:
          client-id: ${{ vars.SFE_BOARD_APP_CLIENT_ID }}
          private-key: ${{ secrets.SFE_BOARD_APP_PRIVATE_KEY }}
      # The Action's README names only personal access tokens. It takes the App's token
      # too, since all it does is read the board and add the issue with
      # addProjectV2ItemById, which the App's token can do.
      - uses: actions/add-to-project@v2
        with:
          project-url: BOARD_URL
          github-token: ${{ steps.token.outputs.token }}
"""

# A new repo has no code yet, so there's nothing for these targets to build, check or
# test. setup and check pass (FR-36, FR-162), and check and test are there for FR-801-1
# and FR-65.
NEW_MAKEFILE = """\
# The software factory runs these targets on this repo. setup builds the project's
# environment, and check runs the project's checks. test runs the project's tests, or
# only one file's with `make test FILE=<path>`. check has to run every test that test
# runs. Each does nothing until the project gives it commands.
.PHONY: setup check test

setup:

check:

test:
"""

# Meets FR-690-2.
NEW_SETTINGS_FILE = f"""\
# This repo's settings for the software factory.

[protected_files]
# The files that hold this repo's checks or their settings. A run that changes one has
# to give a reason. Add the project's others, such as its linter's config. An entry
# that ends in / covers every file under that folder.
paths = [
    "{MAKEFILE}",
    "{CHECKS_WORKFLOW_FILE}",
    "{CLAUDE_SETTINGS_FILE}",
    "{SETTINGS_FILE}",
]
"""


class InitError(Exception):
    """The repo can't be set up. The message says why, in words for the owner."""


@dataclass(frozen=True)
class FileChange:
    # The file's path in the repo.
    path: str
    text: str
    # What differs, for the owner.
    line: str


def file_changes(
    repo: Path, templates: Path, default_branch: str, *, deployed: bool
) -> list[FileChange]:
    """The files that make the checkout at `repo` set up for the factory.

    A file the repo already has is left as it is (FR-56), apart from four.
    `.claude/settings.json` gets the factory's entries. The add-to-board workflow, the
    workflow that deletes branches and a deployed project's deploy workflow are each
    replaced whole when they differ.
    """
    board = factory_config().board
    url = f"https://github.com/orgs/{board.owner}/projects/{board.number}"
    changes = [
        settings_change(repo),
        workflow_change(repo, WORKFLOW_FILE, WORKFLOW.replace("BOARD_URL", url)),
        workflow_change(repo, DELETE_BRANCHES_WORKFLOW_FILE, DELETE_BRANCHES_WORKFLOW),
    ]
    if deployed:
        # Meets FR-774-2.
        text = deploy_workflow(default_branch)
        changes.append(workflow_change(repo, DEPLOY_WORKFLOW_FILE, text))
    # A project changes its checks workflow to fit its own setup, so one that's there
    # is never replaced.
    if not (repo / CHECKS_WORKFLOW_FILE).exists():
        line = f"{CHECKS_WORKFLOW_FILE} is missing. It gets added."
        changes.append(FileChange(CHECKS_WORKFLOW_FILE, CHECKS_WORKFLOW, line))
    # Meets FR-54. A spec starts from its template, as the project contract allows.
    for path in SPECS.values():
        if not (repo / path).exists():
            text = read_template(templates / Path(path).name)
            changes.append(FileChange(path, text, f"{path} is missing. It gets added."))
    if not (repo / MAKEFILE).exists():
        # Meets FR-102.
        line = (
            f"{MAKEFILE} is missing. It gets added, with setup, check and test targets."
            " Its check target does nothing until the project gives it its checks, and"
            " its test target does nothing until the project gives it its tests."
        )
        changes.append(FileChange(MAKEFILE, NEW_MAKEFILE, line))
    if not (repo / SETTINGS_FILE).exists():
        # Meets FR-690-3.
        line = (
            f"{SETTINGS_FILE} is missing. It gets added, with a list of protected"
            " files. Add the project's other files that hold its checks or their"
            " settings to the list, such as its linter's config."
        )
        changes.append(FileChange(SETTINGS_FILE, NEW_SETTINGS_FILE, line))
    return [change for change in changes if change is not None]


def settings_change(repo: Path) -> FileChange | None:
    """Sets the factory's entries in `.claude/settings.json`, and keeps every other one.

    An entry of the factory's that has another value, such as a plugin that's `false`,
    is changed. One that's already right is left as it is (FR-56).
    """
    text = read_settings_text(repo / CLAUDE_SETTINGS_FILE)
    settings = parse_settings(text)
    # Each call changes `settings` in place, and returns what it lacked, in words that
    # follow "doesn't" in the line below.
    missing = [
        *set_up_marketplace(settings),
        *turn_on_plugins(settings),
        *add_permission_rules(settings),
    ]
    if not missing:
        return None
    *others, last = missing
    listed = f"{', '.join(others)} or {last}" if others else last
    line = f"{CLAUDE_SETTINGS_FILE} doesn't {listed}. It gets added."
    # Meets FR-721-1.
    return FileChange(CLAUDE_SETTINGS_FILE, with_value(text, settings), line)


def set_up_marketplace(settings: dict[str, JsonValue]) -> list[str]:
    marketplaces = json_object(settings.get("extraKnownMarketplaces", {}))
    marketplace = json_object(marketplaces.get(MARKETPLACE, {}))
    missing = []
    if marketplace.get("source") != MARKETPLACE_SOURCE:
        missing.append("name the factory's marketplace")
        marketplace["source"] = MARKETPLACE_SOURCE
    # Meets FR-689-9.
    if marketplace.get("autoUpdate") is not True:
        missing.append("update the factory's plugins automatically")
        marketplace["autoUpdate"] = True
    if missing:
        marketplaces[MARKETPLACE] = marketplace
        settings["extraKnownMarketplaces"] = marketplaces
    return missing


def turn_on_plugins(settings: dict[str, JsonValue]) -> list[str]:
    plugins = json_object(settings.get("enabledPlugins", {}))
    off = [plugin for plugin in PLUGINS if plugins.get(plugin) is not True]
    if off:
        settings["enabledPlugins"] = {**plugins, **dict.fromkeys(off, True)}
    return [PLUGINS[plugin] for plugin in off]


def add_permission_rules(settings: dict[str, JsonValue]) -> list[str]:
    permissions = json_object(settings.get("permissions", {}))
    missing: list[str] = []
    for name, rules in PERMISSION_RULES.items():
        there = json_list(permissions.get(name, []))
        lacking = [rule for rule in rules if rule not in there]
        if lacking:
            permissions[name] = [*there, *lacking]
            missing.extend(f"have the {name} rule {rule}" for rule in lacking)
    if missing:
        settings["permissions"] = permissions
    return missing


def read_settings_text(path: Path) -> str:
    try:
        # newline="" keeps a line break of \r\n, which Python otherwise reads as \n.
        return path.read_text(encoding="utf-8", newline="")
    except FileNotFoundError:
        return "{}\n"
    except UnicodeDecodeError as error:
        message = f"The repo's {CLAUDE_SETTINGS_FILE} isn't UTF-8: {error}"
        raise InitError(message) from error


def parse_settings(text: str) -> dict[str, JsonValue]:
    try:
        settings: JsonValue = json.loads(text)
    except json.JSONDecodeError as error:
        message = f"The repo's {CLAUDE_SETTINGS_FILE} isn't valid JSON: {error}"
        raise InitError(message) from error
    return json_object(settings)


def json_object(value: JsonValue) -> dict[str, JsonValue]:
    if not isinstance(value, dict):
        message = (
            f"The repo's {CLAUDE_SETTINGS_FILE} has {value!r} where an object goes."
        )
        raise InitError(message)
    return value


def json_list(value: JsonValue) -> list[JsonValue]:
    if not isinstance(value, list):
        message = f"The repo's {CLAUDE_SETTINGS_FILE} has {value!r} where a list goes."
        raise InitError(message)
    return value


def workflow_change(repo: Path, file: str, text: str) -> FileChange | None:
    path = repo / file
    if not path.exists():
        line = f"{file} is missing. It gets added."
    # As bytes, so a file that isn't UTF-8 differs, rather than stopping the script.
    elif path.read_bytes() != text.encode():
        line = f"{file} differs from the init script's. It gets replaced."
    else:
        return None
    return FileChange(file, text, line)


def read_template(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        message = (
            f"There's no template at {path}. Run this from the factory repo's root."
        )
        raise InitError(message) from error


def write(repo: Path, changes: list[FileChange]) -> None:
    for change in changes:
        path = repo / change.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(change.text, encoding="utf-8")
