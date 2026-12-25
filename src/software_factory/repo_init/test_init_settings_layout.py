"""Tests that the init script keeps the layout of a project's `.claude/settings.json`.

No test runs Prettier, since this repo doesn't have it. The text a test expects is what
`prettier --check` passes with its default settings, where the test says so.
"""

import json
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.repo_init.conftest import INIT_BRANCH, file_on, init
from software_factory.repo_init.fake_init_github import FakeInitGitHub

if TYPE_CHECKING:
    from pathlib import Path

SETTINGS = ".claude/settings.json"

# A project's file that lacks only the automatic updates. Its short list is on one
# line, as Prettier has it.
ONLY_UPDATES_MISSING = r"""{
  "extraKnownMarketplaces": {
    "software-factory": {
      "source": {
        "source": "github",
        "repo": "nimbusscale-org/software-factory"
      }
    }
  },
  "enabledPlugins": {
    "software-factory-standards@software-factory": true,
    "software-factory-operations@software-factory": true
  },
  "permissions": {
    "allow": ["Bash(gh pr merge:*)"],
    "ask": [
      "Edit(/tsconfig*.json)",
      "Edit(/packages/*/tsconfig*.json)",
      "Edit(/eslint.config.*)",
      "Edit(/.prettierrc.json)",
      "Edit(/.prettierignore)",
      "Edit(/lefthook.yml)",
      "Edit(/Makefile)",
      "Edit(/.claude/settings.json)",
      "Edit(/.claude/hooks/**)"
    ]
  },
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/check-edited-file.sh"
          }
        ]
      }
    ]
  }
}
"""

NEW_FILE = """\
{
  "extraKnownMarketplaces": {
    "software-factory": {
      "source": {
        "source": "github",
        "repo": "nimbusscale-org/software-factory"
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

# The blank line, the list and object on one line, and the accented letter each change
# when the whole file is written again from its values.
OWN_ENTRIES = r"""{
    "env": { "GREETING": "café" },

    "permissions": {
        "deny": ["Read(/secrets/**)", "Read(/.env)"]
    }
}
"""
OWN_ENTRIES_SET_UP = r"""{
    "env": { "GREETING": "café" },

    "permissions": {
        "deny": ["Read(/secrets/**)", "Read(/.env)"],
        "allow": ["Bash(gh pr merge:*)"],
        "ask": ["Edit(/.claude/settings.json)", "Edit(/.claude/hooks/**)"]
    },
    "extraKnownMarketplaces": {
        "software-factory": {
            "source": {
                "source": "github",
                "repo": "nimbusscale-org/software-factory"
            },
            "autoUpdate": true
        }
    },
    "enabledPlugins": {
        "software-factory-standards@software-factory": true,
        "software-factory-operations@software-factory": true
    }
}
"""

# Has every entry. Each one the init script adds is on a line of its own, and is never
# the last in its list or object, so a test can take any one line out.
EVERY_ENTRY = r"""{
    "env": { "GREETING": "café" },

    "extraKnownMarketplaces": {
        "software-factory": {
            "autoUpdate": true,
            "source": { "source": "github", "repo": "nimbusscale-org/software-factory" }
        }
    },
    "enabledPlugins": {
        "software-factory-standards@software-factory": true,
        "software-factory-operations@software-factory": true,
        "other@elsewhere": false
    },
    "permissions": {
        "deny": ["Read(/secrets/**)", "Read(/.env)"],
        "allow": [
            "Bash(gh pr merge:*)",
            "Bash(npm test:*)"
        ],
        "ask": [
            "Edit(/.claude/settings.json)",
            "Edit(/.claude/hooks/**)",
            "Edit(/Makefile)"
        ]
    }
}
"""


def settings_after_init(remote: Path, author: Path, start: str) -> str:
    """The settings file on the init script's branch, for a repo that has `start`."""
    (author / ".claude").mkdir()
    commit_file(author, SETTINGS, start)
    run_git("push", "--quiet", "origin", "main", cwd=author)
    init(FakeInitGitHub(), remote)
    return file_on(remote, INIT_BRANCH, SETTINGS) or ""


def lines_without_commas(text: str) -> list[str]:
    """The text's lines, each without a comma at its end.

    A line that gets a comma, since an entry now follows it, counts as unchanged.
    """
    return [line.removesuffix(",") for line in text.splitlines()]


def test_init_adds_one_entry_and_keeps_the_text_of_the_rest(
    remote: Path, author: Path
) -> None:
    after = settings_after_init(remote, author, ONLY_UPDATES_MISSING)

    source_end = 'software-factory"\n      }'
    assert ONLY_UPDATES_MISSING.count(source_end) == 1
    # FR-721-1: this text also passes `prettier --check`.
    assert after == ONLY_UPDATES_MISSING.replace(
        source_end, source_end + ',\n      "autoUpdate": true'
    )


def test_init_adds_a_settings_file_in_prettiers_format(remote: Path) -> None:
    init(FakeInitGitHub(), remote)

    # Bug: a settings file the init script added failed `prettier --check`.
    assert file_on(remote, INIT_BRANCH, SETTINGS) == NEW_FILE


def test_init_adds_whole_sections_in_the_files_own_indent(
    remote: Path, author: Path
) -> None:
    after = settings_after_init(remote, author, OWN_ENTRIES)

    # FR-721-1.
    assert after == OWN_ENTRIES_SET_UP


@pytest.mark.parametrize("indent", ["    ", "\t"], ids=["4 spaces", "tab"])
@pytest.mark.parametrize(
    "entry",
    [
        '"autoUpdate": true',
        '"software-factory-standards@software-factory": true',
        '"software-factory-operations@software-factory": true',
        '"Bash(gh pr merge:*)"',
        '"Edit(/.claude/settings.json)"',
        '"Edit(/.claude/hooks/**)"',
    ],
)
def test_init_adds_the_one_missing_entry_on_a_line_of_its_own(
    remote: Path, author: Path, entry: str, indent: str
) -> None:
    every_entry = EVERY_ENTRY.replace("    ", indent)
    [entry_line] = [x for x in every_entry.splitlines() if x.strip() == f"{entry},"]
    start = every_entry.replace(f"{entry_line}\n", "")

    after = settings_after_init(remote, author, start)

    json.loads(after)
    lines = lines_without_commas(after)
    # FR-721-1: the entry's line is the only one added, and no other line changes.
    lines.remove(entry_line.removesuffix(","))
    assert lines == lines_without_commas(start)


@pytest.mark.parametrize(
    "entry",
    ['"autoUpdate": ', '"software-factory-operations@software-factory": '],
    ids=["automatic updates", "operations plugin"],
)
def test_init_changes_only_the_line_of_an_entry_with_another_value(
    remote: Path, author: Path, entry: str
) -> None:
    start = EVERY_ENTRY.replace(f"{entry}true", f"{entry}false")

    # FR-721-1.
    assert settings_after_init(remote, author, start) == EVERY_ENTRY


def test_init_adds_a_rule_to_a_list_on_one_line_and_keeps_the_other_lines(
    remote: Path, author: Path
) -> None:
    list_on_lines = """[
            "Bash(gh pr merge:*)",
            "Bash(npm test:*)"
        ]"""
    start = EVERY_ENTRY.replace(list_on_lines, '["Bash(npm test:*)"]')
    before_list, after_list = start.split('["Bash(npm test:*)"]')

    after = settings_after_init(remote, author, start)

    # FR-721-1: the list's own line has to change, and no other does.
    assert after.startswith(before_list)
    assert after.endswith(after_list)
    # FR-689-10.
    allow = json.loads(after)["permissions"]["allow"]
    assert allow == ["Bash(npm test:*)", "Bash(gh pr merge:*)"]
