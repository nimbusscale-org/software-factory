#!/usr/bin/env python3
# Restates TR-62 for projects, which can't read the factory's specs.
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

- In Python, each function named test_... in a file named test_*.py or *_test.py.
- In TypeScript, each it(...) or test(...) call whose first argument is a string, in a
  file named *.test.ts, *.test.tsx, *.spec.ts or *.spec.tsx. A modifier such as
  it.only(...) or test.skip(...) still makes it a test.

A test names a rule when its body has a comment, # in Python or // in TypeScript, that
names a spec ID the doc check counts as one, such as FR-5 or F-SEC-2, or starts with
Bug:. Where the comment sits, and whether the ID fits what the asserts check, are left to
a reviewer.

It reads TypeScript without a parser, so a ( or ) without its pair in a JSX text can hide
where a test ends.

Prints one line for each test that names no rule:  <file>:<line> <name>
The line is the def's, or the it( or test( call's. The name is the function's, or the
string given to it or test. It exits 1 when it prints any, 0 when it prints none, and 2
when it can't run, with the reason on stderr. A file that doesn't parse is named on
stderr and skipped, since the project's own tests fail on it.
"""

import ast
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
# The modifiers that still make a call a test. Others, such as test.each(...) or
# test.todo(...), take no test body as their first call.
MODIFIERS = {"only", "skip", "concurrent", "fails", "failing"}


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


def python_tests(text: str) -> list[Test]:
    """Each test function in a Python file. Raises SyntaxError or tokenize.TokenError
    when the file doesn't parse."""
    tree = ast.parse(text)
    comments: dict[int, list[str]] = {}
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.COMMENT:
            comments.setdefault(token.start[0], []).append(token.string)
    tests = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
            node.name.startswith("test_")
        ):
            end = node.end_lineno or node.lineno
            body = [c for n in range(node.lineno, end + 1) for c in comments.get(n, [])]
            tests.append(Test(node.lineno, node.name, body))
    return sorted(tests, key=lambda test: test.line)


# --- TypeScript ---------------------------------------------------------------------


@dataclass
class Token:
    # "comment" for a // comment, "string" for a string or a template literal, "word"
    # for a name, keyword or number, and "punct" for anything else.
    kind: str
    text: str
    line: int


# A / after one of these starts a regular expression, not a division.
BEFORE_REGEX = set("(,=:[!&|?{};+-*%<>~^")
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
                self.tokens.append(Token("comment", text[self.at : end], self.line))
                self.at = end
            elif text.startswith("/*", self.at):
                end = text.find("*/", self.at + 2)
                self.skip_to(len(text) if end < 0 else end + 2)
            elif c in "'\"":
                self.quoted(c)
            elif c == "`":
                self.tokens.append(Token("string", "", self.line))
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
                self.tokens.append(Token("word", text[self.at : end], self.line))
                self.at = end
            else:
                self.braces += {"{": 1, "}": -1}.get(c, 0)
                self.tokens.append(Token("punct", c, self.line))
                self.at += 1
        return self.tokens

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
            self.tokens.append(Token("punct", quote, self.line))
            self.at += 1
            return
        self.tokens.append(Token("string", text[self.at + 1 : end], self.line))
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
            self.tokens.append(Token("punct", "/", self.line))
            self.at += 1
            return
        end += 1
        while end < len(text) and text[end].isalpha():
            end += 1
        self.tokens.append(Token("string", text[self.at : end], self.line))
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
        at = start + 1
        while (
            at + 1 < len(tokens)
            and tokens[at].text == "."
            and tokens[at + 1].text in MODIFIERS
        ):
            at += 2
        if at + 1 >= len(tokens) or tokens[at].text != "(":
            continue
        if tokens[at + 1].kind != "string":
            continue
        end = closing(tokens, at)
        body = [t.text for t in tokens[at:end] if t.kind == "comment"]
        tests.append(Test(token.line, tokens[at + 1].text, body))
    return tests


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
    text = Path(path).read_text(encoding="utf-8", errors="replace")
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


def check() -> list[str]:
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
    for path in paths:
        try:
            tests = unnamed(path)
        except (SyntaxError, tokenize.TokenError, ValueError) as error:
            message = f"check_tests.py: skipped {path}, which doesn't parse: {error}"
            print(message, file=sys.stderr)
            continue
        # A name can span lines, such as a template literal's, and the output has one
        # line for each test.
        lines += [f"{path}:{test.line} {' '.join(test.name.split())}" for test in tests]
    return lines


def main() -> int:
    run_with_newer_python()
    if sys.argv[1:]:
        print("usage: check_tests.py, run from the repo root", file=sys.stderr)
        return 2
    try:
        lines = check()
    except CheckError as error:
        print(f"check_tests.py: {error}", file=sys.stderr)
        return 2
    for line in lines:
        print(line)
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
