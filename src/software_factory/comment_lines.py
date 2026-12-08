"""Whether two versions of an acceptance test file differ only in comment lines
(FR-597-1). When the check can't tell, the answer is no."""

import difflib
import io
import re
import tokenize
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


class CantTellError(Exception):
    """The check can't tell the file's comment lines from its other lines."""


def only_comment_lines_differ(file: str, before: str, after: str) -> bool:
    """Whether each line the comparison of `before` with `after` adds, removes or
    changes is a comment line in each of the two that has it. `file` is the file's
    path, whose suffix gives its language."""
    comment_lines = LANGUAGES.get(PurePosixPath(file).suffix)
    if comment_lines is None:
        return False
    try:
        before_comments = comment_lines(before)
        after_comments = comment_lines(after)
    except CantTellError:
        return False
    matcher = difflib.SequenceMatcher(
        None, before.split("\n"), after.split("\n"), autojunk=False
    )
    for tag, before_start, before_end, after_start, after_end in matcher.get_opcodes():
        if tag == "equal":
            continue
        removed = range(before_start, before_end)
        added = range(after_start, after_end)
        if not before_comments.issuperset(removed) or not after_comments.issuperset(
            added
        ):
            return False
    return True


# The tokens that hold nothing of a line, so a line that has only them and a comment is
# a comment line.
LAYOUT_TOKENS = frozenset(
    {
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENDMARKER,
    }
)
# Each token that opens an f-string or a t-string, with the one that closes it. A
# comment can sit in a replacement field between them, which is still in the string.
STRING_ENDS = {
    tokenize.FSTRING_START: tokenize.FSTRING_END,
    tokenize.TSTRING_START: tokenize.TSTRING_END,
}


# The lines that start with `#` and still count as code, since each one changes how
# the file is run: a shebang, and an encoding declaration, which Python reads on the
# file's first two lines to decode the rest of it.
PYTHON_DIRECTIVE = re.compile(r"#!|[ \t\f]*#.*?coding[:=]")


def python_comment_lines(text: str) -> frozenset[int]:
    """The index of each comment line in Python source. Python's own tokenizer tells
    a comment from a line in a string."""
    comments: set[int] = set()
    code: set[int] = set()
    open_strings: list[int] = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            first_row, last_row = token.start[0], token.end[0]
            if token.type == tokenize.COMMENT:
                comments.add(first_row - 1)
            elif token.type in STRING_ENDS:
                open_strings.append(first_row)
            elif token.type in STRING_ENDS.values():
                code.update(row - 1 for row in range(open_strings.pop(), last_row + 1))
            elif token.type not in LAYOUT_TOKENS:
                code.update(row - 1 for row in range(first_row, last_row + 1))
    except (tokenize.TokenError, SyntaxError) as error:
        raise CantTellError from error
    for index, line in enumerate(text.split("\n")[:2]):
        if PYTHON_DIRECTIVE.match(line):
            code.add(index)
    return frozenset(comments - code)


# The words after which a `/` in TypeScript starts a regular expression, not a
# division, though each one is read like a name.
KEYWORDS_BEFORE_A_VALUE = frozenset(
    {
        "await",
        "case",
        "delete",
        "do",
        "else",
        "in",
        "instanceof",
        "new",
        "of",
        "return",
        "throw",
        "typeof",
        "void",
        "yield",
    }
)


class SlashedScanner:
    """Finds the comment lines of a language whose comment marker is `//`, by reading
    its strings and its `/* */` comments, so a line in one isn't taken for a comment
    line.

    It reads TypeScript, whose template literals can hold code in `${}` and whose `/`
    can start a regular expression, or Go, whose backquoted strings are raw. It can't
    read JSX, whose text can hold a line that starts with `//` and isn't a comment.
    """

    def __init__(
        self,
        text: str,
        *,
        typescript: bool,
        jsx: bool = False,
        is_directive: Callable[[str], object],
    ) -> None:
        self.text = text
        self.typescript = typescript
        self.jsx = jsx
        self.is_directive = is_directive
        # What each open level of the text is, from the outside in: "code", or for
        # TypeScript "template" and for Go "raw" for a backquoted string.
        self.levels = ["code"]
        # For each level of code, how many of its `{` are still open.
        self.braces = [0]
        self.in_block_comment = False
        # In TypeScript, what the last token in code was: "value", after which a `/`
        # divides, "operator", after which it starts a regular expression, or
        # "brace", after which the check can't tell.
        self.last = "operator"

    def comment_lines(self) -> frozenset[int]:
        if "\r" in self.text.replace("\r\n", "\n") or (
            self.typescript
            and (
                "\N{LINE SEPARATOR}" in self.text
                or "\N{PARAGRAPH SEPARATOR}" in self.text
            )
        ):
            # A line break that isn't `\n`, which would put the lines of the
            # language and of the comparison out of step.
            raise CantTellError
        comments = set()
        for index, line in enumerate(self.text.split("\n")):
            if self.in_code() and self.is_comment(line.lstrip(" \t")):
                comments.add(index)
            else:
                self.read(line)
        if self.levels != ["code"] or self.in_block_comment:
            raise CantTellError
        return frozenset(comments)

    def in_code(self) -> bool:
        return self.levels[-1] == "code" and not self.in_block_comment

    def is_comment(self, stripped: str) -> bool:
        return stripped.startswith("//") and not self.is_directive(stripped)

    def read(self, line: str) -> None:
        """Reads one line, and leaves the levels as they are at its end."""
        at = 0
        while at < len(line):
            if self.in_block_comment:
                end = line.find("*/", at)
                if end < 0:
                    return
                self.in_block_comment = False
                at = end + 2
            elif self.levels[-1] == "raw":
                end = line.find("`", at)
                if end < 0:
                    return
                self.levels.pop()
                self.last = "value"
                at = end + 1
            elif self.levels[-1] == "template":
                at = self.read_template(line, at)
            else:
                at = self.read_code(line, at)

    def read_template(self, line: str, at: int) -> int:
        char = line[at]
        if char == "\\":
            return at + 2
        if char == "`":
            self.levels.pop()
            self.last = "value"
            return at + 1
        if line.startswith("${", at):
            self.levels.append("code")
            self.braces.append(0)
            self.last = "operator"
            return at + 2
        return at + 1

    def read_code(self, line: str, at: int) -> int:
        char = line[at]
        if line.startswith("//", at):
            return len(line)
        if line.startswith("/*", at):
            self.in_block_comment = True
            return at + 2
        if char in "'\"`":
            return self.open_quote(line, at)
        if self.typescript and not char.isspace():
            return self.read_typescript_code(line, at)
        return at + 1

    def open_quote(self, line: str, at: int) -> int:
        if line[at] == "`":
            self.levels.append("template" if self.typescript else "raw")
            return at + 1
        self.last = "value"
        return quoted_end(line, at)

    def read_typescript_code(self, line: str, at: int) -> int:
        char = line[at]
        if char == "/":
            return self.read_slash(line, at)
        if char == "}":
            return self.close_brace(at)
        if self.jsx and char == "<" and self.last != "value" and starts_jsx(line, at):
            raise CantTellError
        if char.isalnum() or char in "_$":
            return self.read_word(line, at)
        if char == "{":
            self.braces[-1] += 1
        self.last = "value" if char in ")]" else "operator"
        return at + 1

    def read_slash(self, line: str, at: int) -> int:
        if self.last == "brace":
            raise CantTellError
        if self.last == "operator":
            self.last = "value"
            return regex_end(line, at)
        self.last = "operator"
        return at + 1

    def read_word(self, line: str, at: int) -> int:
        end = at + 1
        while end < len(line) and (line[end].isalnum() or line[end] in "_$"):
            end += 1
        word = line[at:end]
        self.last = "operator" if word in KEYWORDS_BEFORE_A_VALUE else "value"
        return end

    def close_brace(self, at: int) -> int:
        if self.braces[-1] > 0:
            self.braces[-1] -= 1
            # A block or an object literal can end here, and a `/` after a block
            # starts a regular expression, while one after an object divides.
            self.last = "brace"
            return at + 1
        if len(self.levels) == 1:
            raise CantTellError
        # The end of a template literal's `${}`.
        self.levels.pop()
        self.braces.pop()
        return at + 1


def starts_jsx(line: str, at: int) -> bool:
    """Whether the `<` at `at`, where a value can start, opens a JSX element or
    fragment."""
    following = line[at + 1 : at + 2]
    return following == ">" or following.isalpha()


def quoted_end(line: str, start: int) -> int:
    """Where the string or rune that opens at `start` ends. Raises CantTellError when it
    doesn't end on its line."""
    quote = line[start]
    at = start + 1
    while at < len(line):
        if line[at] == "\\":
            at += 2
        elif line[at] == quote:
            return at + 1
        else:
            at += 1
    raise CantTellError


def regex_end(line: str, start: int) -> int:
    """Where the TypeScript regular expression that opens at `start` ends, its flags
    included. Raises CantTellError when it doesn't end on its line."""
    at = start + 1
    in_class = False
    while at < len(line):
        char = line[at]
        if char == "\\":
            at += 2
            continue
        if in_class:
            in_class = char != "]"
        elif char == "[":
            in_class = True
        elif char == "/":
            at += 1
            while at < len(line) and line[at].isalnum():
                at += 1
            return at
        at += 1
    raise CantTellError


# The lines that start with the comment marker and still count as code, since each one
# changes how the file is built or run. In TypeScript, a triple-slash directive, and a
# pragma such as `// @ts-ignore` or `//@vitest-environment`. In Go, a build constraint,
# with or without a space before `+build`, and each line whose `//` has no space after
# it, such as `//go:build`, `//line` or `//export`, since that's the form Go gives its
# directives.
TYPESCRIPT_DIRECTIVE = re.compile(r"///|//[ \t]*@")
GO_DIRECTIVE = re.compile(r"//[^ \t\r]|//[ \t]*\+build")


def typescript_comment_lines(text: str) -> frozenset[int]:
    return SlashedScanner(
        text, typescript=True, is_directive=TYPESCRIPT_DIRECTIVE.match
    ).comment_lines()


def tsx_comment_lines(text: str) -> frozenset[int]:
    return SlashedScanner(
        text, typescript=True, jsx=True, is_directive=TYPESCRIPT_DIRECTIVE.match
    ).comment_lines()


def go_comment_lines(text: str) -> frozenset[int]:
    return SlashedScanner(
        text, typescript=False, is_directive=GO_DIRECTIVE.match
    ).comment_lines()


# The languages the check reads, by file suffix. It can't tell for a file in any other
# language.
LANGUAGES: dict[str, Callable[[str], frozenset[int]]] = {
    ".py": python_comment_lines,
    ".ts": typescript_comment_lines,
    ".tsx": tsx_comment_lines,
    ".go": go_comment_lines,
}
