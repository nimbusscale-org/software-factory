#!/usr/bin/env python3
# Restates TR-62 and TR-63 for projects, which can't read the factory's specs.
"""Finds each of a project's tests that names no rule, as tests.md in this folder asks.

Usage, from the repo root, with no arguments:

    python3 <this folder>/check_tests.py

It needs git, and Python 3.10 or newer. It uses nothing outside Python's standard library,
apart from check_docs.py in this folder, whose way of reading the settings file it shares.

It reads each file in the repo that git doesn't ignore, and leaves out each path that
`[check_tests] ignore` in the project's software-factory.toml matches, if the project sets
it. The patterns are written like a .gitignore, and git matches them. The list is for
files such as test fixtures, which aren't the project's tests.

A test is:

- In Python, each function named test_... in a file named test_*.py or *_test.py, at
  the top of the file or in a test class. A test class is a class at the top of the
  file, or in another test class, whose name starts with Test or that has a base other
  than object.
- In TypeScript, each it(...) or test(...) call whose first argument is a string, in a
  file named *.test.ts, *.test.tsx, *.spec.ts or *.spec.tsx. A modifier such as
  it.only(...), it.each(table)(...) or test.skipIf(slow)(...) still makes it a test.

A test names a rule when its body has a comment, # in Python or // in TypeScript, that
names a spec ID the doc check counts as one, such as FR-5 or F-SEC-2, or starts with
Bug:. Where the comment sits, and whether the ID fits what the asserts check, are left to
a reviewer.

It reads TypeScript without a parser, so a ( or ) without its pair in a JSX text can hide
where a test ends.

Prints one line for each test that names no rule:  <file>:<line> <name>
The line is the def's, or the it( or test( call's. The name is the function's, or the
string given to it or test. It exits 0 when it prints none, and 1 when it prints any.
It exits 2 instead when it can't run, or can't read a test file's Python tokens, with the
reason on stderr. When it can't read a file, it still prints each test it flags in the
others.
"""

import io
import os
import re
import sys
import tokenize
from dataclasses import dataclass
from pathlib import Path

# Python puts this folder on sys.path itself, unless it runs with -I or -P.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_docs import (
    CITE,
    CheckError,
    git,
    git_paths,
    ignore_list,
    realpath,
    run_with_newer_python,
)

PYTHON_FILE = re.compile(r"(?:^|/)(?:test_[^/]*|[^/]*_test)\.py$")
TYPESCRIPT_FILE = re.compile(r"\.(?:test|spec)\.tsx?$")
# A comment's marker, and the spaces after it.
PYTHON_COMMENT = re.compile(r"^#\s*")
TYPESCRIPT_COMMENT = re.compile(r"^//\s*")
# The modifiers that still make a call a test, such as it.only("name", body).
MODIFIERS = {
    "only",
    "skip",
    "concurrent",
    "sequential",
    "fails",
    "failing",
    "fail",
    "fixme",
}
# The modifiers that take arguments of their own first, such as
# it.each(table)("name", body), it.each`table`("name", body), test.for(table)("name",
# body) or it.skipIf(slow)("name", body). A call with any other modifier, such as Jest's
# test.todo("name") or test.describe(...), isn't a test.
TAKE_ARGUMENTS = {"each", "for", "skipIf", "runIf", "if", "todoIf", "failsIf"}


@dataclass(frozen=True)
class Test:
    line: int
    name: str
    # Each comment in the test's body, with its marker.
    comments: list[str]


def names_a_rule(comment: str, marker: re.Pattern[str]) -> bool:
    text = marker.sub("", comment, count=1)
    return bool(CITE.search(text)) or text.startswith("Bug:")


# --- Python -------------------------------------------------------------------------


@dataclass
class Block:
    """An indented block of a Python file, or the file itself."""

    # The column of the line that opens it. The file's is -1.
    column: int
    # Whether a function named test_... in it is a test: in the file itself, or in a
    # test class.
    holds_tests: bool
    # The test it's the body of, if it's one.
    test: Test | None = None


def python_tests(text: str) -> list[Test]:
    """Each test in a Python file, found much as pytest finds one: a function named
    test_... at the top of the file, or a method named test_... of a test class. A test
    class is a class at the top of the file, or in another test class, whose name starts
    with Test or that has a base other than object.

    It reads the file's tokens, not its syntax tree, so it also reads a file that the
    running Python can't parse, such as one whose syntax only a newer Python knows. Raises tokenize.TokenError or SyntaxError, such as for an
    indent that matches no outer one, when it can't read the file's tokens.
    """
    tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    stack = [Block(-1, holds_tests=True)]
    # A block whose header has ended, waiting for the indent that starts its body.
    opening: Block | None = None
    # A test whose body is the rest of its def's line.
    one_line: Test | None = None
    tests = []
    line_start = True
    for at, token in enumerate(tokens):
        kind = token.type
        if kind == tokenize.COMMENT:
            # A comment belongs to each test it's indented further than, so one on a line
            # of its own after a test's last statement is still in its body.
            column = token.start[1]
            blocks = [*stack, opening] if opening else stack
            for block in blocks:
                if block and block.test and column > block.column:
                    block.test.comments.append(token.string)
            if one_line:
                one_line.comments.append(token.string)
            continue
        if kind in (tokenize.NL, tokenize.ENCODING):
            continue
        if kind == tokenize.INDENT:
            stack.append(opening or Block(token.start[1], holds_tests=False))
            opening = None
        elif kind == tokenize.DEDENT:
            stack.pop()
        elif kind == tokenize.NEWLINE:
            one_line = None
        elif line_start and kind == tokenize.NAME and token.string in DEF_WORDS:
            header = block_header(tokens, at, holds_tests=stack[-1].holds_tests)
            if header is not None:
                block, ends_line = header
                if block.test:
                    tests.append(block.test)
                if ends_line:
                    opening = block
                else:
                    one_line = block.test
        line_start = kind in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
    return tests


DEF_WORDS = {"async", "def", "class"}


def block_header(
    tokens: list[tokenize.TokenInfo], at: int, *, holds_tests: bool
) -> tuple[Block, bool] | None:
    """The block that the def or class header starting at `at` opens, and whether its
    body starts on a line of its own. None when it isn't a def or class header."""
    column = tokens[at].start[1]
    if tokens[at].string == "async":
        at += 1
    word = tokens[at].string
    if word not in ("def", "class") or at + 1 >= len(tokens):
        return None
    name = tokens[at + 1]
    depth = 0
    rest = []
    for after in range(at + 2, len(tokens)):
        token = tokens[after]
        if token.type == tokenize.OP and token.string in "([{":
            depth += 1
        elif token.type == tokenize.OP and token.string in ")]}":
            depth -= 1
        elif token.type == tokenize.OP and token.string == ":" and depth == 0:
            break
        rest.append(token.string)
    else:
        return None
    following = next(
        (
            t
            for t in tokens[after + 1 :]
            if t.type not in (tokenize.COMMENT, tokenize.NL)
        ),
        None,
    )
    ends_line = following is None or following.type == tokenize.NEWLINE
    if word == "class":
        # pytest collects a class named Test..., and any subclass of unittest.TestCase,
        # whose base can be a project's own class from another file. So a class with a
        # base is taken for a test class.
        is_test_class = name.string.startswith("Test") or any(
            part.isidentifier() and part != "object" for part in rest
        )
        return Block(column, holds_tests=holds_tests and is_test_class), ends_line
    test = None
    if holds_tests and name.string.startswith("test_"):
        test = Test(name.start[0], name.string, [])
    return Block(column, holds_tests=False, test=test), ends_line


# --- TypeScript ---------------------------------------------------------------------


@dataclass
class Token:
    # "comment" for a // comment, "string" for a string or a template literal, "word"
    # for a name, keyword or number, and "punct" for anything else.
    kind: str
    text: str
    line: int
    # How many template literals' ${...} it's inside.
    in_templates: int


# A / after one of these starts a regular expression, not a division. A < is left out,
# since in TSX a / after one is a closing tag's, as in </p>, and taking it for a regular
# expression can hide a ). A } is handled in regex_can_start().
BEFORE_REGEX = set("(,=:[!&|?{;+-*%>~^")
WORDS_BEFORE_REGEX = {
    "return",
    "typeof",
    "case",
    "do",
    "else",
    "in",
    "of",
    "new",
    "delete",
    "void",
    "throw",
    "yield",
    "await",
}


class TypeScriptScanner:
    """Splits TypeScript into the tokens the check needs. It knows strings, template
    literals, regular expressions and comments, so a bracket or a quote in one of them
    doesn't count as code."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.at = 0
        self.line = 1
        self.tokens: list[Token] = []
        # For each template literal whose ${ is open: the brace depth it opened at, and
        # the index of its token.
        self.templates: list[tuple[int, int]] = []
        self.braces = 0

    def scan(self) -> list[Token]:
        text = self.text
        while self.at < len(text):
            c = text[self.at]
            if c == "\n":
                self.line += 1
                self.at += 1
            elif c.isspace():
                self.at += 1
            elif text.startswith("//", self.at):
                end = text.find("\n", self.at)
                end = len(text) if end < 0 else end
                self.add("comment", text[self.at : end])
                self.at = end
            elif text.startswith("/*", self.at):
                end = text.find("*/", self.at + 2)
                self.skip_to(len(text) if end < 0 else end + 2)
            elif c in "'\"":
                self.quoted(c)
            elif c == "`":
                self.add("string", "")
                self.template(len(self.tokens) - 1, self.at + 1)
            elif c == "}" and self.templates and self.templates[-1][0] == self.braces:
                _, index = self.templates.pop()
                self.template(index, self.at + 1)
            elif c == "/" and self.regex_can_start():
                self.regex()
            elif c.isalnum() or c in "_$":
                end = self.at
                while end < len(text) and (text[end].isalnum() or text[end] in "_$"):
                    end += 1
                self.add("word", text[self.at : end])
                self.at = end
            else:
                self.braces += {"{": 1, "}": -1}.get(c, 0)
                self.add("punct", c)
                self.at += 1
        return self.tokens

    def add(self, kind: str, text: str) -> None:
        self.tokens.append(Token(kind, text, self.line, len(self.templates)))

    def skip_to(self, end: int) -> None:
        self.line += self.text.count("\n", self.at, end)
        self.at = end

    def quoted(self, quote: str) -> None:
        """A string in quotes. A quote that nothing on its line closes, such as an
        apostrophe in a JSX text, is only a character. Otherwise it would hide a ) after
        it on the line."""
        text = self.text
        end = self.at + 1
        while end < len(text) and text[end] not in (quote, "\n"):
            end += 2 if text[end] == "\\" else 1
        if text[end : end + 1] != quote:
            self.add("punct", quote)
            self.at += 1
            return
        self.add("string", text[self.at + 1 : end])
        self.at = end + 1

    def template(self, index: int, start: int) -> None:
        """A template literal's text from `start`, up to its end or its next ${."""
        text = self.text
        end = start
        while end < len(text) and text[end] != "`" and not text.startswith("${", end):
            end += 2 if text[end] == "\\" else 1
        self.tokens[index].text += text[start:end]
        if text.startswith("${", end):
            self.tokens[index].text += "${…}"
            self.templates.append((self.braces, index))
            self.skip_to(end + 2)
        else:
            self.skip_to(min(end + 1, len(text)))

    def regex_can_start(self) -> bool:
        if not self.tokens:
            return True
        last = self.tokens[-1]
        if last.kind == "punct" and last.text == "}":
            # A / after a } starts a regular expression, as in a statement after a
            # block, unless it ends a TSX tag, as in size={size} />.
            return self.text[self.at + 1 : self.at + 2] != ">"
        if last.kind == "punct":
            return last.text in BEFORE_REGEX
        return last.kind == "word" and last.text in WORDS_BEFORE_REGEX

    def regex(self) -> None:
        text = self.text
        end = self.at + 1
        in_class = False
        while end < len(text) and text[end] != "\n":
            c = text[end]
            if c == "\\":
                end += 1
            elif c == "[":
                in_class = True
            elif c == "]":
                in_class = False
            elif c == "/" and not in_class:
                break
            end += 1
        # A / that nothing on its line closes, such as in a JSX closing tag, is only a
        # character, for the reason quoted() gives.
        if text[end : end + 1] != "/":
            self.add("punct", "/")
            self.at += 1
            return
        end += 1
        while end < len(text) and text[end].isalpha():
            end += 1
        self.add("string", text[self.at : end])
        self.at = min(end, len(text))


def typescript_tests(text: str) -> list[Test]:
    """Each it(...) or test(...) call in a TypeScript file whose first argument is a
    string."""
    tokens = TypeScriptScanner(text).scan()
    tests = []
    for start, token in enumerate(tokens):
        if token.kind != "word" or token.text not in ("it", "test"):
            continue
        # A call such as regex.test(...) is a method, not a test.
        if start > 0 and tokens[start - 1].text == ".":
            continue
        at = after_modifiers(tokens, start + 1)
        if at + 1 >= len(tokens) or tokens[at].text != "(":
            continue
        if tokens[at + 1].kind != "string":
            continue
        end = closing(tokens, at)
        body = [t.text for t in tokens[at:end] if t.kind == "comment"]
        tests.append(Test(token.line, tokens[at + 1].text, body))
    return tests


def after_modifiers(tokens: list[Token], at: int) -> int:
    """The index of the first token after the modifiers that start at `at`, with any
    arguments of their own."""
    while at + 1 < len(tokens) and tokens[at].text == ".":
        modifier = tokens[at + 1].text
        if modifier in MODIFIERS:
            at += 2
        elif modifier in TAKE_ARGUMENTS and at + 2 < len(tokens):
            at = after_type_arguments(tokens, at + 2)
            if at < len(tokens) and tokens[at].kind == "string":
                at = after_template(tokens, at)
            elif at < len(tokens) and tokens[at].text == "(":
                at = closing(tokens, at) + 1
        else:
            break
    return at


def after_type_arguments(tokens: list[Token], at: int) -> int:
    """The index after the type arguments that start at `at`, such as the <[number]> of
    it.each<[number]>(table), or `at` when there are none."""
    if at >= len(tokens) or tokens[at].text != "<":
        return at
    depth = 0
    for after in range(at, len(tokens)):
        text = tokens[after].text
        if text == "<":
            depth += 1
        # The > of a => in a function type closes nothing.
        elif text == ">" and tokens[after - 1].text != "=":
            depth -= 1
            if depth == 0:
                return after + 1
    return len(tokens)


def after_template(tokens: list[Token], at: int) -> int:
    """The index after the string at `at`, past the tokens of any ${...} in it, which
    the scanner gives after the string's own token."""
    depth = tokens[at].in_templates
    at += 1
    while at < len(tokens) and tokens[at].in_templates > depth:
        at += 1
    return at


def closing(tokens: list[Token], opening: int) -> int:
    """The index of the ) that closes the ( at `opening`, or the end of the file."""
    depth = 0
    for at in range(opening, len(tokens)):
        token = tokens[at]
        if token.kind != "punct":
            continue
        if token.text == "(":
            depth += 1
        elif token.text == ")":
            depth -= 1
            if depth == 0:
                return at
    return len(tokens)


# --- Running it ---------------------------------------------------------------------


def ignored(patterns: list[str]) -> set[str]:
    """Each path in the working tree that the ignore list matches."""
    if not patterns:
        return set()
    excludes = [f"--exclude={pattern}" for pattern in patterns]
    return set(git_paths("ls-files", "--cached", "--others", "--ignored", *excludes))


def unnamed(path: str) -> list[Test]:
    """Each test in the file at `path` that names no rule."""
    # utf-8-sig drops a byte order mark, which tokenize would otherwise join to the first
    # name, so a test on the first line would be missed.
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    if PYTHON_FILE.search(path):
        tests = python_tests(text)
        marker = PYTHON_COMMENT
    else:
        tests = typescript_tests(text)
        marker = TYPESCRIPT_COMMENT
    return [
        test
        for test in tests
        if not any(names_a_rule(comment, marker) for comment in test.comments)
    ]


def check() -> tuple[list[str], list[str]]:
    """A line for each test that names no rule, and one for each file it can't read."""
    top = git("rev-parse", "--show-toplevel").strip()
    if realpath(top) != realpath(os.getcwd()):
        message = "check_tests.py runs from the repo root"
        raise CheckError(message)
    left_out = ignored(ignore_list("check_tests"))
    paths = sorted(
        p
        for p in set(
            git_paths("ls-files", "--cached", "--others", "--exclude-standard")
        )
        if (PYTHON_FILE.search(p) or TYPESCRIPT_FILE.search(p))
        and p not in left_out
        and os.path.isfile(p)
    )
    lines = []
    unread = []
    for path in paths:
        try:
            tests = unnamed(path)
        except (SyntaxError, tokenize.TokenError) as error:
            unread.append(f"check_tests.py: can't read {path}: {error}")
            continue
        # A name can span lines, such as a template literal's, and the output has one
        # line for each test.
        lines += [f"{path}:{test.line} {' '.join(test.name.split())}" for test in tests]
    return lines, unread


def main() -> int:
    run_with_newer_python()
    if sys.argv[1:]:
        print("usage: check_tests.py, run from the repo root", file=sys.stderr)
        return 2
    try:
        lines, unread = check()
    except CheckError as error:
        print(f"check_tests.py: {error}", file=sys.stderr)
        return 2
    for line in lines:
        print(line)
    if unread:
        # The tests in a file it can't read aren't checked, so the check didn't pass.
        print("\n".join(unread), file=sys.stderr)
        return 2
    if lines:
        print(
            "check_tests.py: each test above names no rule. It needs a comment in its"
            " body that names a spec ID or starts with Bug:, as tests.md says.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
