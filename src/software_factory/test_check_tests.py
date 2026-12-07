import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path

from software_factory.conftest import run_git

CHECK_TESTS = (
    Path(__file__).parents[2]
    / "plugins"
    / "standards"
    / "skills"
    / "standards"
    / "check_tests.py"
)

PYTHON_TESTS = """def helper():
    return 7


def test_deals_seven_tiles():
    # Deal to one player.
    assert helper() == 7


def test_deals_to_each_player():
    # TR-62.
    assert helper() == 7


def test_keeps_the_last_player():
    # Bug: the deal skipped the last player.
    assert helper() == 7
"""

TYPESCRIPT_TESTS = """import { deal } from "../src/tiles";

describe("deal", () => {
  it("deals seven tiles", () => {
    expect(deal().length).toBe(7);
  });

  it("deals to each player", () => {
    // TR-62.
    expect(deal().length).toBe(7);
  });
});
"""

TSX_TESTS = """test("draws the board", () => {
  // Bug: the board drew no tiles.
  expect(true).toBe(true);
});

test("draws each tile", () => {
  expect(true).toBe(true);
});
"""


@dataclass(frozen=True)
class ScriptResult:
    returncode: int | None
    stdout: str
    stderr: str


async def run_python(script: Path, cwd: Path) -> ScriptResult:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        str(script),
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    return ScriptResult(process.returncode, stdout.decode(), stderr.decode())


def check_tests(repo: Path, files: dict[str, str]) -> ScriptResult:
    """Runs the script from the root of a repo that holds `files`."""
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    run_git("init", "--quiet", cwd=repo)
    run_git("add", "--all", cwd=repo)
    return asyncio.run(run_python(CHECK_TESTS, repo))


def flagged(result: ScriptResult) -> list[str]:
    return [line for line in result.stdout.splitlines() if line.strip()]


def line_naming(lines: list[str], name: str) -> str:
    [line] = [line for line in lines if name in line]
    return line


def test_flags_each_python_test_that_names_no_rule(tmp_path: Path) -> None:
    result = check_tests(
        tmp_path,
        {
            "tests/test_tiles.py": PYTHON_TESTS,
            "tiles_test.py": "def test_counts_tiles():\n    assert 7 == 7\n",
            # Not a test file, so its function isn't a test.
            "src/tiles.py": "def test_shape():\n    return 7\n",
        },
    )

    # TR-62: a comment that names no spec ID or bug isn't a rule comment, and a
    # helper isn't a test.
    lines = flagged(result)
    assert len(lines) == 2
    first = line_naming(lines, "test_deals_seven_tiles")
    assert "tests/test_tiles.py" in first
    assert "5" in first
    second = line_naming(lines, "test_counts_tiles")
    assert "tiles_test.py" in second
    assert "1" in second
    assert result.returncode == 1


def test_flags_each_typescript_test_that_names_no_rule(tmp_path: Path) -> None:
    result = check_tests(
        tmp_path,
        {"tests/tiles.test.ts": TYPESCRIPT_TESTS, "tests/board.spec.tsx": TSX_TESTS},
    )

    # TR-62.
    lines = flagged(result)
    assert len(lines) == 2
    first = line_naming(lines, "draws each tile")
    assert "tests/board.spec.tsx" in first
    assert "6" in first
    second = line_naming(lines, "deals seven tiles")
    assert "tests/tiles.test.ts" in second
    assert "4" in second
    assert result.returncode == 1


def test_passes_when_each_test_names_a_rule(tmp_path: Path) -> None:
    result = check_tests(
        tmp_path,
        {
            "tests/test_tiles.py": "def test_deals():\n    # TR-62.\n    assert True\n",
            "tests/tiles.test.ts": (
                'it("deals", () => {\n  // Bug: no tiles.\n  expect(1).toBe(1);\n});\n'
            ),
        },
    )

    # TR-62.
    assert flagged(result) == []
    assert result.returncode == 0


def test_leaves_out_the_paths_the_ignore_list_matches(tmp_path: Path) -> None:
    result = check_tests(
        tmp_path,
        {
            "software-factory.toml": '[check_tests]\nignore = ["fixtures/"]\n',
            "fixtures/test_case.py": "def test_case():\n    assert True\n",
            "tests/test_tiles.py": "def test_deals():\n    # TR-62.\n    assert True\n",
        },
    )

    # TR-62.
    assert flagged(result) == []
    assert result.returncode == 0
