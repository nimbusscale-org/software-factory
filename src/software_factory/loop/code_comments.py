"""The code comments in a file, docstrings included, each with the code around it."""

import ast
import importlib.util
import io
import re
import tokenize
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

DOC_CHECK_SCRIPT = (
    Path(__file__).parents[3]
    / "plugins"
    / "standards"
    / "skills"
    / "standards"
    / "check_docs.py"
)
PYTHON_SUFFIXES = frozenset({".py"})
OTHER_SUFFIXES = frozenset({".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"})
# The lines above and below a comment that the code around it takes, in a file that
# isn't Python, or a Python file that Python can't parse.
WINDOW_LINES = 20
# The lines after a module's docstring that the code around it takes.
MODULE_START_LINES = 20

type Function = ast.FunctionDef | ast.AsyncFunctionDef
type WithDocstring = ast.Module | ast.ClassDef | Function


def load_doc_check() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_docs", DOC_CHECK_SCRIPT)
    if spec is None or spec.loader is None:
        message = f"The doc check script at {DOC_CHECK_SCRIPT} can't be loaded."
        raise ImportError(message)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def doc_check_pattern(name: str) -> re.Pattern[str]:
    """One of the doc check script's patterns, read from the script so the two can't
    drift apart."""
    pattern = getattr(DOC_CHECK, name)
    if not isinstance(pattern, re.Pattern):
        message = f"The doc check script's {name} isn't a pattern."
        raise TypeError(message)
    return pattern


def doc_check_text(name: str) -> str:
    text = getattr(DOC_CHECK, name)
    if not isinstance(text, str):
        message = f"The doc check script's {name} isn't a string."
        raise TypeError(message)
    return text


DOC_CHECK = load_doc_check()
COMMENT_LINE = doc_check_pattern("COMMENT_LINE")


@dataclass(frozen=True)
class CodeComment:
    path: str
    # The comment's first and last line in its file, counted from 1.
    start: int
    end: int
    # The comment's lines as the file holds them.
    text: str
    # The code around the comment, the comment's lines included.
    context: str


def has_comments(path: str) -> bool:
    return PurePosixPath(path).suffix in PYTHON_SUFFIXES | OTHER_SUFFIXES


def find_comments(path: str, text: str) -> list[CodeComment]:
    """Each comment block in the file at `path`, which holds `text`, apart from a
    comment at the end of a line of code, and each docstring when it's a Python file
    that Python can parse. A file that `has_comments` refuses has none."""
    lines = file_lines(text)
    suffix = PurePosixPath(path).suffix
    if suffix in PYTHON_SUFFIXES:
        try:
            return PythonFile(path, lines).comments()
        except SyntaxError:
            return window_comments(path, lines, hash_comment_lines(lines))
    if suffix in OTHER_SUFFIXES:
        return window_comments(path, lines, script_comment_lines(lines))
    return []


def file_lines(text: str) -> list[str]:
    """The file's lines, split only where git splits them, so their numbers are the
    ones git's diff gives. `str.splitlines` also splits at a form feed, for one."""
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    return lines[:-1] if lines and not lines[-1] else lines


def hash_comment_lines(lines: list[str]) -> set[int]:
    return {
        n
        for n, line in enumerate(lines, 1)
        if COMMENT_LINE.match(line)
        and line.lstrip().startswith("#")
        and not is_shebang(lines, n)
    }


def script_comment_lines(lines: list[str]) -> set[int]:
    """Each line that starts a `//` or `/*` comment, or that's in a `/* ... */`
    comment. A line that starts with `#`, such as a private field, or with `*` outside
    a `/* ... */` comment, such as a generator method, is code. A line in a string or
    a template literal that starts with `//` or `/*` counts too, since this reads no
    more of the language than its comments."""
    numbers: set[int] = set()
    in_block = False
    for n, line in enumerate(lines, 1):
        code = line.lstrip()
        if in_block or code.startswith(("//", "/*")):
            numbers.add(n)
        if in_block:
            in_block = "*/" not in code
        elif code.startswith("/*"):
            in_block = "*/" not in code[2:]
    return numbers


def blocks(numbers: set[int]) -> list[tuple[int, int]]:
    """Each run of consecutive line numbers, as its first and last."""
    runs: list[tuple[int, int]] = []
    for n in sorted(numbers):
        if runs and runs[-1][1] == n - 1:
            runs[-1] = (runs[-1][0], n)
        else:
            runs.append((n, n))
    return runs


def is_shebang(lines: list[str], n: int) -> bool:
    return n == 1 and lines[0].startswith("#!")


def cut(lines: list[str], start: int, end: int) -> str:
    return "\n".join(lines[start - 1 : end])


def window_comments(
    path: str, lines: list[str], numbers: set[int]
) -> list[CodeComment]:
    return [
        CodeComment(
            path=path,
            start=start,
            end=end,
            text=cut(lines, start, end),
            context=cut(
                lines, max(1, start - WINDOW_LINES), min(len(lines), end + WINDOW_LINES)
            ),
        )
        for start, end in blocks(numbers)
    ]


class PythonFile:
    def __init__(self, path: str, lines: list[str]) -> None:
        self.path = path
        self.lines = lines
        # Python also ends a line at a lone carriage return, and git doesn't. A space
        # in its place keeps Python's line numbers the same as git's.
        self.source = "\n".join(line.replace("\r", " ") for line in lines) + "\n"
        self.tree = ast.parse(self.source)
        self.functions = [
            node
            for node in ast.walk(self.tree)
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        ]

    def comments(self) -> list[CodeComment]:
        found = [
            self.comment(start, end, self.block_context(start, end))
            for start, end in blocks(self.comment_lines())
        ]
        for node in ast.walk(self.tree):
            if isinstance(
                node,
                ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef,
            ):
                found += self.docstring(node)
        return sorted(found, key=lambda comment: comment.start)

    def comment_lines(self) -> set[int]:
        """Each line whose first token is a comment, other than a shebang. A line in a
        string that starts with `#`, or a line of code that starts with `*`, isn't
        one."""
        readline = io.StringIO(self.source).readline
        return {
            token.start[0]
            for token in tokenize.generate_tokens(readline)
            if token.type == tokenize.COMMENT
            and not token.line[: token.start[1]].strip()
            and not is_shebang(self.lines, token.start[0])
        }

    def comment(self, start: int, end: int, context: tuple[int, int]) -> CodeComment:
        return CodeComment(
            path=self.path,
            start=start,
            end=end,
            text=cut(self.lines, start, end),
            context=cut(self.lines, *context),
        )

    def block_context(self, start: int, end: int) -> tuple[int, int]:
        function = self.function_around(start, end)
        if function is not None:
            return function
        return start, self.last_line_under(start, end)

    def function_around(self, start: int, end: int) -> tuple[int, int] | None:
        """The innermost function that holds the lines, from its first decorator."""
        spans = [
            span
            for node in self.functions
            if (span := function_span(node))[0] <= start and end <= span[1]
        ]
        return max(spans, key=lambda span: span[0], default=None)

    def last_line_under(self, start: int, end: int) -> int:
        """The last of the lines under the comment, up to the first blank line or the
        first line indented less than the comment's first line."""
        indent = indent_of(self.lines[start - 1])
        last = end
        for line in self.lines[end:]:
            if not line.strip() or indent_of(line) < indent:
                break
            last += 1
        return last

    def docstring(self, node: WithDocstring) -> list[CodeComment]:
        if not (
            node.body
            and isinstance(first := node.body[0], ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            return []
        start, end = first.lineno, first.end_lineno or first.lineno
        if isinstance(node, ast.Module):
            context = (1, min(len(self.lines), end + MODULE_START_LINES))
        elif isinstance(node, ast.ClassDef):
            context = (function_span(node)[0], self.last_line_under(start, end))
        else:
            context = function_span(node)
        return [self.comment(start, end, context)]


def function_span(node: Function | ast.ClassDef) -> tuple[int, int]:
    first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
    return first, node.end_lineno or node.lineno


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip())
