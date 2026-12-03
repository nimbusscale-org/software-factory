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
  test.todo("shuffles");
});
"""

JSX_TEXT = """test("shows the score", () => {
  render(<p>Don't stop</p>);
  render(<a href="/scores">Won't stop</a>);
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
'''


def test_flags_typescript_tests_by_their_calls(tmp_path: Path) -> None:
    result = check_tests(tmp_path, {"tiles.test.ts": TYPESCRIPT_CALLS})

    # TR-62: a call with a modifier such as .only is a test, and a method call such as
    # pattern.test(...) isn't. test.each(...) and test.todo(...) have no test body as
    # their first call, so they aren't tests either.
    assert flagged(result) == ["tiles.test.ts:3 deals ${…} tiles"]


def test_text_in_jsx_doesnt_hide_where_a_test_ends(tmp_path: Path) -> None:
    result = check_tests(tmp_path, {"board.test.tsx": JSX_TEXT})

    # TR-62: the apostrophes and the / in the JSX text aren't strings or a regular
    # expression, so the first test ends before the second test's comment. A /* */
    # comment isn't a rule comment.
    assert flagged(result) == ["board.test.tsx:1 shows the score"]


def test_python_rule_comment_is_a_comment_not_a_string(tmp_path: Path) -> None:
    result = check_tests(tmp_path, {"test_tiles.py": PYTHON_TESTS})

    # TR-62: a method is a test too, and an ID in a string isn't a comment.
    assert flagged(result) == ["test_tiles.py:2 test_deals"]
