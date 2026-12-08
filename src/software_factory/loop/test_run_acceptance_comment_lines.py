from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    PASSING_MAKEFILE,
    RUN_BRANCH,
    board_status,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.roles.fake_agent_sdk import RawMessage


CHANGED = (
    "## Acceptance test files the implementer changed, which the workflow put back"
)
# Each acceptance test fails until the work adds TILES.md, whatever its language.
MAKEFILE = PASSING_MAKEFILE.replace("test:\n\t@true", "test:\n\t@test -f TILES.md")

# Defines the items the acceptance tests cite, so the run's doc check passes.
SPEC = (
    "# Functional spec\n\n## F-SEC-1. Tiles\n\n"
    "**FR-3.** The game shall have tiles.\n\n"
    "**FR-26.** The game shall show its tiles.\n"
)

PYTHON_FILE = "tests/test_tiles.py"
PYTHON = """\
# Checks the tiles.
def test_tiles():
    # FR-3.
    text = open("TILES.md").read()  # the tiles
    assert "Tiles" in text
"""
PYTHON_STRINGS = '''\
EXPECTED = """
# Tiles
"""


def test_tiles():
    """Checks the tiles."""
    # FR-3.
    assert open("TILES.md").read() == EXPECTED.lstrip()
'''
# An unclosed string, which Python's tokenizer can't read. Its name isn't a test file's,
# so the project's test check doesn't read it.
BROKEN_FILE = "tests/tiles_fixture.py"
PYTHON_BROKEN = '# FR-3.\nTEXT = """\n'

TS_FILE = "tests/tiles.test.ts"
TSX_FILE = "tests/tiles.test.tsx"
TS = """\
/// <reference types="vitest" />
// @vitest-environment node
import { expect, test } from "vitest";

const EXPECTED = `
// Tiles
`;

test("tiles", () => {
  // FR-3.
  expect(EXPECTED).toContain("Tiles");
});
"""

GO_FILE = "tiles/tiles_test.go"
GO = """\
//go:build linux
// +build linux

package tiles

import "testing"

const expected = `
// Tiles
`

func TestTiles(t *testing.T) {
\t// FR-3.
\tif expected == "" {
\t\tt.Fatal("no tiles")
\t}
}
"""

SHELL_FILE = "tests/needs_tiles.sh"
SHELL = "# Checks the tiles.\ntest -f TILES.md\n"


@dataclass(frozen=True)
class Case:
    """An acceptance test file, as the acceptance branch has it, and as the implementer
    leaves it, or None when the implementer deletes it."""

    file: str
    before: str
    after: str | None


def changed(text: str, old: str, new: str) -> str:
    assert old in text
    return text.replace(old, new, 1)


KEPT = [
    pytest.param(
        Case(PYTHON_FILE, PYTHON, changed(PYTHON, "    # FR-3.", "    # FR-26.")),
        id="python-changed-comment",
    ),
    pytest.param(
        Case(PYTHON_FILE, PYTHON, changed(PYTHON, "def test", "# FR-26.\ndef test")),
        id="python-added-comment",
    ),
    pytest.param(
        Case(PYTHON_FILE, PYTHON, changed(PYTHON, "# Checks the tiles.\n", "")),
        id="python-removed-comment",
    ),
    pytest.param(
        Case(TS_FILE, TS, changed(TS, "  // FR-3.", "  // FR-26.")),
        id="ts-changed-comment",
    ),
    pytest.param(
        Case(
            TS_FILE,
            TS,
            changed(TS, 'test("tiles"', '// Checks the tiles.\ntest("tiles"'),
        ),
        id="ts-added-comment",
    ),
    pytest.param(
        Case(TSX_FILE, TS, changed(TS, "  // FR-3.", "  // FR-26.")),
        id="tsx-changed-comment",
    ),
    pytest.param(
        Case(GO_FILE, GO, changed(GO, "\t// FR-3.", "\t// FR-26.")),
        id="go-changed-comment",
    ),
]

PUT_BACK = [
    pytest.param(
        Case(PYTHON_FILE, PYTHON, changed(PYTHON, '"Tiles" in', '"Tile" in')),
        id="python-changed-assert",
    ),
    pytest.param(
        Case(
            PYTHON_FILE,
            PYTHON,
            changed(PYTHON, '    assert "Tiles"', '    # assert "Tiles"'),
        ),
        id="python-commented-out-assert",
    ),
    pytest.param(
        Case(PYTHON_FILE, PYTHON, changed(PYTHON, "# the tiles", "# the tile file")),
        id="python-end-of-line-comment",
    ),
    pytest.param(
        Case(PYTHON_FILE, PYTHON, changed(PYTHON, "def test", "\ndef test")),
        id="python-added-blank-line",
    ),
    pytest.param(
        Case(
            PYTHON_FILE,
            PYTHON_STRINGS,
            changed(PYTHON_STRINGS, "# Tiles", "# More tiles"),
        ),
        id="python-line-in-a-string",
    ),
    pytest.param(
        Case(
            PYTHON_FILE,
            PYTHON_STRINGS,
            changed(PYTHON_STRINGS, "Checks the tiles.", "Checks the tile file."),
        ),
        id="python-docstring",
    ),
    pytest.param(
        Case(BROKEN_FILE, PYTHON_BROKEN, changed(PYTHON_BROKEN, "# FR-3.", "# FR-26.")),
        id="python-that-does-not-tokenize",
    ),
    pytest.param(
        Case(TS_FILE, TS, changed(TS, 'types="vitest"', 'types="node"')),
        id="ts-triple-slash",
    ),
    pytest.param(
        Case(TS_FILE, TS, changed(TS, "environment node", "environment jsdom")),
        id="ts-at-directive",
    ),
    pytest.param(
        Case(TS_FILE, TS, changed(TS, "  // FR-3.", "  // @ts-ignore")),
        id="ts-comment-made-a-directive",
    ),
    pytest.param(
        Case(TS_FILE, TS, changed(TS, "// Tiles", "// More tiles")),
        id="ts-line-in-a-template-literal",
    ),
    pytest.param(
        Case(GO_FILE, GO, changed(GO, "//go:build linux", "//go:build ignore")),
        id="go-build-directive",
    ),
    pytest.param(
        Case(GO_FILE, GO, changed(GO, "// +build linux", "// +build ignore")),
        id="go-plus-build",
    ),
    pytest.param(
        Case(GO_FILE, GO, changed(GO, "// Tiles", "// More tiles")),
        id="go-line-in-a-raw-string",
    ),
    pytest.param(
        Case(
            SHELL_FILE,
            SHELL,
            changed(SHELL, "Checks the tiles", "Checks the tile file"),
        ),
        id="language-not-listed",
    ),
    pytest.param(Case(PYTHON_FILE, PYTHON, None), id="deleted"),
]


# A second acceptance test file, whose rule comment the implementer fixes in each run.
# The fix stands, whatever happens to the case's file.
FIXED_FILE = "tests/test_more_tiles.py"
FIXED_BEFORE = (
    'def test_more_tiles():\n    # FR-3.\n    assert open("TILES.md").read()\n'
)
FIXED_AFTER = changed(FIXED_BEFORE, "# FR-3.", "# FR-26.")


def put_back_list(comment: str) -> str:
    """The text of the PR comment's list of acceptance test files put back."""
    assert CHANGED in comment
    return comment.split(CHANGED, 1)[1].split("\n## ", 1)[0].strip()


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE, "docs/functional-spec.md": SPEC})
    return author


def run_with_change(
    remote: Path, author: Path, tmp_path: Path, case: Case
) -> FakeGitHub:
    """Runs an issue whose acceptance test file is changed as `case` says, and whose
    other acceptance test file gets a comment fix."""
    push_acceptance_branch(author, {case.file: case.before, FIXED_FILE: FIXED_BEFORE})
    work = {"TILES.md": "Tiles\n", case.file: case.after, FIXED_FILE: FIXED_AFTER}
    roles = ScriptedQuery(
        [
            implementer_turn(work, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()
    start_run(services(github, roles, remote, tmp_path / "home"))
    return github


def at_tip(remote: Path, file: str) -> str | None:
    """The file as the run branch's last commit has it, or None when it has none."""
    listed = run_git("ls-tree", "--name-only", RUN_BRANCH, "--", file, cwd=remote)
    if not listed:
        return None
    return run_git("show", f"{RUN_BRANCH}:{file}", cwd=remote) + "\n"


def pr_comment(github: FakeGitHub) -> str:
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    return comment


@pytest.mark.parametrize("case", KEPT)
def test_change_only_to_comment_lines_of_an_acceptance_test_stands(
    remote: Path, author: Path, tmp_path: Path, case: Case
) -> None:
    github = run_with_change(remote, author, tmp_path, case)

    # FR-597-1.
    assert at_tip(remote, case.file) == case.after
    assert at_tip(remote, FIXED_FILE) == FIXED_AFTER
    # FR-597-3: a file the factory didn't put back isn't listed.
    assert put_back_list(pr_comment(github)) == "None."
    # FR-603-2: the factory put back no file, so the PR has nothing for the owner to
    # settle.
    assert board_status(github) == "In review"


@pytest.mark.parametrize("case", PUT_BACK)
def test_change_to_a_line_that_is_not_a_comment_line_puts_the_file_back(
    remote: Path, author: Path, tmp_path: Path, case: Case
) -> None:
    github = run_with_change(remote, author, tmp_path, case)

    # FR-597-1: the whole file, as the run's first commit has it.
    assert at_tip(remote, case.file) == case.before
    # FR-597-1: the other file's comment fix stands.
    assert at_tip(remote, FIXED_FILE) == FIXED_AFTER
    # FR-597-3: only the file the factory put back.
    assert put_back_list(pr_comment(github)) == f"- `{case.file}`"
    # FR-597-2.
    assert board_status(github) == "Needs attention"


def test_change_to_an_acceptance_test_files_mode_puts_the_file_back(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {PYTHON_FILE: PYTHON, FIXED_FILE: FIXED_BEFORE})
    turn = implementer_turn(
        {"TILES.md": "Tiles\n", FIXED_FILE: FIXED_AFTER}, "Add the tiles"
    )

    def make_executable(cwd: Path) -> list[RawMessage]:
        (cwd / PYTHON_FILE).chmod(0o755)
        return turn.play(cwd)

    roles = ScriptedQuery(
        [
            replace(turn, play=make_executable),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    mode = run_git("ls-tree", RUN_BRANCH, "--", PYTHON_FILE, cwd=remote).split()[0]
    # FR-597-1.
    assert mode == "100644"
    assert at_tip(remote, FIXED_FILE) == FIXED_AFTER
    # FR-597-3.
    assert put_back_list(pr_comment(github)) == f"- `{PYTHON_FILE}`"
    # FR-597-2.
    assert board_status(github) == "Needs attention"
