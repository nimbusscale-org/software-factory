"""Tests the init script's edits to a `.claude/settings.json` in a less usual layout.

The text a test of FR-721-2 expects is what `prettier --check` passes with its default
settings.
"""

import json
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.repo_init.conftest import INIT_BRANCH, file_on, init
from software_factory.repo_init.fake_init_github import FakeInitGitHub
from software_factory.repo_init.files import CLAUDE_SETTINGS_FILE

if TYPE_CHECKING:
    from pathlib import Path

# Has every entry, in Prettier's default format.
SET_UP = """\
{
  "extraKnownMarketplaces": {
    "software-factory": {
      "source": {
        "repo": "nimbusscale-org/software-factory",
        "source": "github"
      },
      "autoUpdate": true
    }
  },
  "enabledPlugins": {
    "software-factory-standards@software-factory": true,
    "software-factory-operations@software-factory": true
  },
  "permissions": {
    "allow": ["Bash(gh pr merge:*)"],
    "ask": ["Edit(/.claude/settings.json)", "Edit(/.claude/hooks/**)"]
  }
}
"""
ASK = '"ask": ["Edit(/.claude/settings.json)", "Edit(/.claude/hooks/**)"]'
REPO = '"repo": "nimbusscale-org/software-factory"'


def settings_after_init(remote: Path, author: Path, start: str) -> str:
    (author / ".claude").mkdir()
    commit_file(author, CLAUDE_SETTINGS_FILE, start)
    run_git("push", "--quiet", "origin", "main", cwd=author)
    init(FakeInitGitHub(), remote)
    return file_on(remote, INIT_BRANCH, CLAUDE_SETTINGS_FILE) or ""


@pytest.mark.parametrize(
    ("right", "other"),
    [
        pytest.param(REPO, '"repo": "someone/else"', id="another repo"),
        pytest.param(
            '"source": "github"\n',
            '"source": "github",\n        "ref": "old"\n',
            id="an extra last key",
        ),
        pytest.param(
            f"{REPO},\n", f'"ref": "old",\n        {REPO},\n', id="an extra first key"
        ),
        pytest.param('"autoUpdate": true', '"autoUpdate": 1', id="1 for true"),
    ],
)
def test_init_changes_only_what_differs_in_an_entry_with_another_value(
    remote: Path, author: Path, right: str, other: str
) -> None:
    start = SET_UP.replace(right, other)
    assert start != SET_UP

    after = settings_after_init(remote, author, start)

    # FR-721-1.
    assert after == SET_UP


def test_init_changes_the_last_of_two_entries_with_one_key(
    remote: Path, author: Path
) -> None:
    update = '"autoUpdate": true'
    start = SET_UP.replace(update, f'{update},\n      "autoUpdate": false')

    after = settings_after_init(remote, author, start)

    # FR-689-9: a JSON reader uses the last one.
    marketplace = json.loads(after)["extraKnownMarketplaces"]["software-factory"]
    assert marketplace["autoUpdate"] is True
    # FR-721-1.
    assert after == start.replace('"autoUpdate": false', update)


def test_init_keeps_the_line_breaks_of_a_file_saved_on_windows(
    remote: Path, author: Path
) -> None:
    windows = SET_UP.replace("\n", "\r\n")
    start = windows.replace(',\r\n      "autoUpdate": true', "")

    # FR-721-1.
    assert settings_after_init(remote, author, start) == windows


def test_init_keeps_the_end_of_a_file_with_no_last_line_break(
    remote: Path, author: Path
) -> None:
    whole = SET_UP.removesuffix("\n")
    start = whole.replace(',\n      "autoUpdate": true', "")

    # FR-721-1.
    assert settings_after_init(remote, author, start) == whole


@pytest.mark.parametrize(
    ("start_ask", "expected_ask"),
    [
        pytest.param(
            '"ask": ["Edit(/a-long-name.json)", "Edit(/.claude/settings.json)"]',
            """"ask": [
      "Edit(/a-long-name.json)",
      "Edit(/.claude/settings.json)",
      "Edit(/.claude/hooks/**)"
    ]""",
            id="a list that no longer fits",
        ),
        pytest.param('"ask": []', ASK, id="an empty list"),
    ],
)
def test_init_adds_a_rule_to_a_list_on_one_line_in_prettiers_format(
    remote: Path, author: Path, start_ask: str, expected_ask: str
) -> None:
    after = settings_after_init(remote, author, SET_UP.replace(ASK, start_ask))

    # FR-721-2.
    assert after == SET_UP.replace(ASK, expected_ask)


def test_init_counts_a_wide_character_as_prettier_does(
    remote: Path, author: Path
) -> None:
    one_line = '["Edit(/日本語日本語日本語日本/**)", "Bash(ls)"]'
    start = SET_UP.replace('["Bash(gh pr merge:*)"]', one_line)

    after = settings_after_init(remote, author, start)

    # FR-721-2: with the added rule, the line has fewer than 80 characters, but takes
    # more than 80 columns.
    assert after == start.replace(
        one_line,
        """[
      "Edit(/日本語日本語日本語日本/**)",
      "Bash(ls)",
      "Bash(gh pr merge:*)"
    ]""",
    )


def test_init_leaves_room_for_the_comma_after_a_list_it_adds_a_rule_to(
    remote: Path, author: Path
) -> None:
    own_rule = f'"Bash({"x" * 34})"'
    allow = f'    "allow": [{own_rule}, "Bash(gh pr merge:*)"]'
    assert len(allow) == 80
    start = f"""{{
  "permissions": {{
    "allow": [{own_rule}]
  }}
}}
"""

    after = settings_after_init(remote, author, start)

    # FR-721-2.
    assert after.startswith(f"""{{
  "permissions": {{
    "allow": [
      {own_rule},
      "Bash(gh pr merge:*)"
    ],
    {ASK}
  }},
""")


def test_init_adds_to_objects_on_one_line_in_prettiers_format(
    remote: Path, author: Path
) -> None:
    start = '{ "permissions": { "deny": ["Read(/.env)"] }, "enabledPlugins": {} }\n'

    after = settings_after_init(remote, author, start)

    # FR-721-2.
    assert (
        after
        == """\
{
  "permissions": {
    "deny": ["Read(/.env)"],
    "allow": ["Bash(gh pr merge:*)"],
    "ask": ["Edit(/.claude/settings.json)", "Edit(/.claude/hooks/**)"]
  },
  "enabledPlugins": {
    "software-factory-standards@software-factory": true,
    "software-factory-operations@software-factory": true
  },
  "extraKnownMarketplaces": {
    "software-factory": {
      "source": {
        "source": "github",
        "repo": "nimbusscale-org/software-factory"
      },
      "autoUpdate": true
    }
  }
}
"""
    )
