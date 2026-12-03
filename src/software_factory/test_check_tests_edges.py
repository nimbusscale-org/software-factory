from typing import TYPE_CHECKING

from software_factory.test_check_tests import check_tests, flagged

if TYPE_CHECKING:
    from pathlib import Path

TYPESCRIPT_CALLS = """const pattern = /it\\("x/;
describe("tiles", () => {
  it.only(`deals ${count} tiles`, () => {
    expect(pattern.test("it")).toBe(false);
  });
  test.skip("draws", () => {
    // TR-62.
  });
  test.each([1, 2])("counts %s", (n) => {});
  it.skipIf(slow)("deals fast", () => {
    // TR-62.
  });
  test.todo("shuffles");
});
"""

JSX_TEXT = """test("shows the score", () => {
  render(<p>Don't stop</p>);
  render(<a href="/scores">Won't stop</a>);
  render(<Board size={size} />); const url = "/scores";
  /* TR-62. */
});

test("shows the board", () => {
  // TR-62.
});
"""

PYTHON_TESTS = '''class TestTiles:
    def test_deals(self):
        text = """
        # TR-62.
        """
        assert text

    async def test_draws(self):
        assert True  # Bug: the draw skipped a tile.


class Helpers:
    def test_shape(self):
        return 7


def test_shuffles():
    def test_order():
        return 7

    assert test_order()
    # TR-62.


def test_counts():
    try:
        pass
    except ValueError, TypeError:
        pass
'''


def test_flags_typescript_tests_by_their_calls(tmp_path: Path) -> None:
    result = check_tests(tmp_path, {"tiles.test.ts": TYPESCRIPT_CALLS})

    # TR-62: a call with a modifier such as .only, or one such as .each(...) that takes
    # arguments of its own first, is a test. A method call such as pattern.test(...)
    # isn't, and neither is test.todo(...), which takes no test body.
    assert flagged(result) == [
        "tiles.test.ts:3 deals ${…} tiles",
        "tiles.test.ts:9 counts %s",
    ]


def test_text_in_jsx_doesnt_hide_where_a_test_ends(tmp_path: Path) -> None:
    result = check_tests(tmp_path, {"board.test.tsx": JSX_TEXT})

    # TR-62: the apostrophes in the JSX text and the / of each tag aren't strings or a
    # regular expression, so the first test ends before the second test's comment. A
    # /* */ comment isn't a rule comment.
    assert flagged(result) == ["board.test.tsx:1 shows the score"]


def test_finds_python_tests_and_their_comments_as_pytest_reads_them(
    tmp_path: Path,
) -> None:
    result = check_tests(tmp_path, {"test_tiles.py": PYTHON_TESTS})

    # TR-62: a test class's method is a test too, and an ID in a string isn't a
    # comment. A test_... function nested in a test, or in a class pytest doesn't
    # collect, isn't a test. A comment after a test's last statement is still in its
    # body. Syntax that only a newer Python parses is still read.
    assert flagged(result) == [
        "test_tiles.py:2 test_deals",
        "test_tiles.py:25 test_counts",
    ]


def test_fails_on_a_python_file_it_cant_read(tmp_path: Path) -> None:
    result = check_tests(
        tmp_path, {"test_tiles.py": "def test_deals():\n    x = (1,\n"}
    )

    # TR-62: the tests in a file it can't read go unchecked, so the check fails.
    assert result.returncode == 2
    assert "test_tiles.py" in result.stderr
