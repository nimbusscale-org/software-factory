"""Which lines of a file in a language whose comments start with `//`, such as
TypeScript or Go, are comment lines."""

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

WHITESPACE = " \t\f\v\N{ZERO WIDTH NO-BREAK SPACE}"

# After one of these, a `/` or a `<` starts a value, such as a regular expression,
# rather than dividing or comparing two values.
OPERATORS = frozenset("(,=:[!&|?{};+-*%<>~^")
KEYWORDS = frozenset(
    {
        *("await", "case", "delete", "do", "else", "extends", "in", "instanceof"),
        *("new", "of", "return", "throw", "typeof", "void", "yield"),
    }
)


class CantTellError(Exception):
    """The check can't tell which lines of the file are comment lines, such as when it
    can't place a line inside or outside a string, or a line holds JSX."""


@dataclass(frozen=True)
class SlashLanguage:
    # Matches the text right after `//` on a line that counts as code, though it starts
    # with the comment marker.
    code_comments: re.Pattern[str]
    # Whether `` ` `` starts a template literal, which `${` can hold code in, rather
    # than a raw string.
    templates: bool
    # Whether a `/` where a value can start begins a regular expression.
    regular_expressions: bool
    # Whether a `<` where a value can start begins JSX, whose text the check can't
    # read.
    jsx: bool
    # Whether a backslash at the end of a line carries a string on to the next line.
    continued_strings: bool
    # Whether these end a line, as `\n` does.
    other_line_ends: str

    def comment_lines(self, lines: Sequence[str]) -> frozenset[int] | None:
        """The index of each comment line in `lines`, or None when the check can't
        tell."""
        scanner = Scanner(self)
        try:
            found = {
                number
                for number, line in enumerate(lines)
                if scanner.is_comment_line(number, line)
            }
            scanner.end()
        except CantTellError:
            return None
        return frozenset(found)


# `///`, and `//` with `@` after any spaces, such as `/// <reference types="vitest" />`,
# `// @ts-ignore` or `// @vitest-environment node`, change how TypeScript checks the
# file or how the tests run, so they count as code.
TYPESCRIPT = SlashLanguage(
    code_comments=re.compile(r"/|\s*@"),
    templates=True,
    regular_expressions=True,
    jsx=False,
    continued_strings=True,
    other_line_ends="\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}",
)
TSX = SlashLanguage(
    code_comments=TYPESCRIPT.code_comments,
    templates=True,
    regular_expressions=True,
    jsx=True,
    continued_strings=True,
    other_line_ends=TYPESCRIPT.other_line_ends,
)
# `//go:`, and `//` with `+build` after any spaces, such as `//go:build ignore`, change
# how Go builds the file, or whether it does, so they count as code.
GO = SlashLanguage(
    code_comments=re.compile(r"go:|\s*\+build"),
    templates=False,
    regular_expressions=False,
    jsx=False,
    continued_strings=False,
    other_line_ends="",
)


@dataclass
class Code:
    # Each `{` this stretch of code opened and hasn't closed.
    depth: int = 0


@dataclass(frozen=True)
class Template:
    pass


@dataclass(frozen=True)
class BlockComment:
    pass


@dataclass(frozen=True)
class RawString:
    pass


@dataclass(frozen=True)
class ContinuedString:
    quote: str


type Frame = Code | Template | BlockComment | RawString | ContinuedString


@dataclass
class Scanner:
    """Follows a file line by line, and knows at the start of each line whether it's in
    code, or inside a string or a block comment."""

    language: SlashLanguage
    # The innermost last. A template literal's `${` opens code inside it.
    stack: list[Frame] = field(default_factory=lambda: [Code()])
    # The last word or character of code, or "" at the start of the file. A string, a
    # number or a regular expression is "0".
    last: str = ""

    def is_comment_line(self, number: int, line: str) -> bool:
        """Whether the line is a comment line, after which the scanner is at the start
        of the next line."""
        text = line.removesuffix("\n").removesuffix("\r")
        if any(end in text for end in self.language.other_line_ends):
            raise CantTellError
        if number == 0 and text.startswith("#!"):
            return False
        rest = text.lstrip(WHITESPACE)
        if isinstance(self.stack[-1], Code) and rest.startswith("//"):
            return not self.language.code_comments.match(rest[2:])
        at = 0
        while at < len(text):
            at = self.step(text, at)
        return False

    def end(self) -> None:
        if self.stack != [Code()]:
            raise CantTellError

    def step(self, text: str, at: int) -> int:
        """Reads on from `at`, and hands back where it stopped."""
        frame = self.stack[-1]
        match frame:
            case Code():
                return self.code(frame, text, at)
            case Template():
                return self.template(text, at)
            case BlockComment():
                return self.closed_by(text, at, "*/")
            case RawString():
                return self.closed_by(text, at, "`")
            case ContinuedString(quote):
                self.stack.pop()
                return self.string(text, at, quote)

    def value_can_start(self) -> bool:
        return self.last == "" or self.last in OPERATORS or self.last in KEYWORDS

    def code(self, frame: Code, text: str, at: int) -> int:
        """Reads the token at `at`, and hands back where the next one starts."""
        char = text[at]
        if char in WHITESPACE:
            return at + 1
        opened = self.opened(text, at)
        if opened is not None:
            return opened
        if char == "<" and self.language.jsx and self.value_can_start():
            following = text[at + 1 : at + 2]
            if following == ">" or following.isalpha():
                raise CantTellError
        if char == "}" and frame.depth == 0:
            return self.close_interpolation(at)
        frame.depth += {"{": 1, "}": -1}.get(char, 0)
        return self.word(text, at)

    def opened(self, text: str, at: int) -> int | None:
        """Reads a comment, a string or a regular expression that starts at `at`, and
        hands back where the next token starts, or None when none starts there."""
        char = text[at]
        if text.startswith("//", at):
            return len(text)
        if text.startswith("/*", at):
            self.stack.append(BlockComment())
            return self.closed_by(text, at + 2, "*/")
        if char == "/" and self.language.regular_expressions and self.value_can_start():
            return self.regular_expression(text, at + 1)
        if char in "\"'":
            return self.string(text, at + 1, char)
        if char == "`":
            return self.backtick(text, at)
        return None

    def backtick(self, text: str, at: int) -> int:
        """Reads on from the `` ` `` at `at`, which opens a template literal or a raw
        string."""
        if self.language.templates:
            self.stack.append(Template())
            return at + 1
        self.stack.append(RawString())
        return self.closed_by(text, at + 1, "`")

    def word(self, text: str, at: int) -> int:
        """Reads the word, number or character at `at` into `last`."""
        end = at + 1
        if text[at].isalpha() or text[at] in "_$" or not text[at].isascii():
            while end < len(text) and (
                text[end].isalnum() or text[end] in "_$" or not text[end].isascii()
            ):
                end += 1
            self.last = text[at:end]
        elif text[at].isdigit():
            while end < len(text) and (text[end].isalnum() or text[end] in "._"):
                end += 1
            self.last = "0"
        else:
            self.last = text[at]
        return end

    def close_interpolation(self, at: int) -> int:
        """Ends the code of a template literal's `${`, at its `}`."""
        if self.stack[-2:-1] != [Template()]:
            raise CantTellError
        self.stack.pop()
        return at + 1

    def template(self, text: str, at: int) -> int:
        end = at
        while end < len(text):
            char = text[end]
            if char == "\\":
                end += 2
            elif char == "`":
                self.stack.pop()
                self.last = "0"
                return end + 1
            elif text.startswith("${", end):
                self.stack.append(Code())
                return end + 2
            else:
                end += 1
        return len(text)

    def closed_by(self, text: str, at: int, closing: str) -> int:
        """Ends the block comment or raw string the stack ends with, at `closing`, if
        the line has it."""
        end = text.find(closing, at)
        if end < 0:
            return len(text)
        if isinstance(self.stack.pop(), RawString):
            self.last = "0"
        return end + len(closing)

    def string(self, text: str, at: int, quote: str) -> int:
        end = at
        while end < len(text):
            char = text[end]
            if char == "\\":
                if end + 1 == len(text) and self.language.continued_strings:
                    self.stack.append(ContinuedString(quote))
                    return len(text)
                end += 2
            elif char == quote:
                self.last = "0"
                return end + 1
            else:
                end += 1
        raise CantTellError

    def regular_expression(self, text: str, at: int) -> int:
        end = at
        in_class = False
        while end < len(text):
            char = text[end]
            if char == "\\":
                end += 2
                continue
            if char == "[":
                in_class = True
            elif char == "]":
                in_class = False
            elif char == "/" and not in_class:
                end += 1
                while end < len(text) and text[end].isalnum():
                    end += 1
                self.last = "0"
                return end
            end += 1
        raise CantTellError
