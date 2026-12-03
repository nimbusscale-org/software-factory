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
  it.skipIf(slow)("deals fast", () => {});
  it.each`
    a    | b
    ${1} | ${2}
  `("adds $a", ({ a }) => {});
  test.for<[number]>([[1]])("sums %i", ([n]) => {});
  test.todo("shuffles");
  it("checks", () => {
    if (ready) { start(); }
    /\\(/.test(name);
  });
  it("names one", () => {
    // TR-62.
  });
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


class ViewTests(BaseViewTest):
    def test_lists(self):
        assert True


def test_shuffles():
    def test_order():
        return 7

    assert test_order()
    # TR-62.


def test_counts():
    total = = 7
'''


def test_flags_typescript_tests_by_their_calls(tmp_path: Path) -> None:
    result = check_tests(tmp_path, {"tiles.test.ts": TYPESCRIPT_CALLS})

    # TR-62: a call with a modifier such as .only is a test. So is one with a modifier
    # that takes arguments of its own first, even as a tagged template with values or
    # with type arguments. A method call such as pattern.test(...) isn't a test, and
    # neither is Jest's test.todo(...). A regular expression after a block's } holds a
    # ( that isn't code, so it doesn't hide where its test ends.
    assert flagged(result) == [
        "tiles.test.ts:3 deals ${…} tiles",
        "tiles.test.ts:9 counts %s",
        "tiles.test.ts:10 deals fast",
        "tiles.test.ts:11 adds $a",
        "tiles.test.ts:15 sums %i",
        "tiles.test.ts:17 checks",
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

    # TR-62: a test class's method is a test too, and a class with a base may be a
    # TestCase, so its methods are tests. An ID in a string isn't a comment. A test_...
    # function nested in a test, or in a class pytest doesn't collect, isn't a test. A
    # comment after a test's last statement is still in its body. Code that Python
    # can't parse, such as syntax only a newer Python knows, is still read.
    assert flagged(result) == [
        "test_tiles.py:2 test_deals",
        "test_tiles.py:18 test_lists",
        "test_tiles.py:30 test_counts",
    ]


def test_reads_a_python_file_that_starts_with_a_byte_order_mark(
    tmp_path: Path,
) -> None:
    result = check_tests(
        tmp_path, {"test_tiles.py": "\ufeffdef test_deals():\n    assert True\n"}
    )

    # TR-62.
    assert flagged(result) == ["test_tiles.py:1 test_deals"]


def test_fails_on_a_python_file_it_cant_read(tmp_path: Path) -> None:
    result = check_tests(
        tmp_path, {"test_tiles.py": "def test_deals():\n    x = (1,\n"}
    )

    # TR-62: the tests in a file it can't read go unchecked, so the check fails.
    assert result.returncode == 2
    assert "test_tiles.py" in result.stderr
