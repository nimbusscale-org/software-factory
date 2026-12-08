"""Whether a change to an acceptance test file changes only its comment lines
(FR-597-1).

A comment line holds a comment and nothing else. When the check can't tell, it counts
a line as code, so the change doesn't stand.
"""

import difflib
import io
import re
import tokenize
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from software_factory.slash_comments import GO, TSX, TYPESCRIPT

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

# Python and TypeScript end a line at a carriage return on its own, and `lines_of`
# doesn't, so the check can't tell which line holds the text after one.
LONE_CARRIAGE_RETURN = re.compile(r"\r(?!\n)")


def python_comment_lines(lines: Sequence[str]) -> frozenset[int] | None:
    """The index of each comment line in `lines`, or None when Python's tokenizer can't
    read them.

    The tokenizer tells a comment from a line inside a string, such as a docstring.
    """
    found: set[int] = set()
    try:
        for token in tokenize.generate_tokens(io.StringIO("".join(lines)).readline):
            if token.type == tokenize.ERRORTOKEN:
                return None
            row, column = token.start
            if token.type == tokenize.COMMENT and not lines[row - 1][:column].strip(
                " \t\f"
            ):
                found.add(row - 1)
    except tokenize.TokenError, SyntaxError:
        return None
    return frozenset(found)


# Each language the check knows, by the suffix of the file's name. Python's comment
# marker is `#`, and none of its comment lines counts as code. The others' is `//`.
LANGUAGES: dict[str, Callable[[Sequence[str]], frozenset[int] | None]] = {
    ".py": python_comment_lines,
    ".ts": TYPESCRIPT.comment_lines,
    ".tsx": TSX.comment_lines,
    ".go": GO.comment_lines,
}


def changes_only_comment_lines(path: str, before: str, after: str) -> bool:
    """Whether each line that `after` adds, removes or changes from `before` is a
    comment line in each of the two that has it.

    `path` is the file's name, whose suffix gives its language.
    """
    if before == after:
        return True
    comment_lines = LANGUAGES.get(PurePosixPath(path).suffix)
    if comment_lines is None:
        return False
    if LONE_CARRIAGE_RETURN.search(before) or LONE_CARRIAGE_RETURN.search(after):
        return False
    old, new = lines_of(before), lines_of(after)
    old_comments, new_comments = comment_lines(old), comment_lines(new)
    if old_comments is None or new_comments is None:
        return False
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    return all(
        old_comments.issuperset(range(old_start, old_end))
        and new_comments.issuperset(range(new_start, new_end))
        for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes()
        if tag != "equal"
    )


def lines_of(text: str) -> list[str]:
    """Each line of `text`, with its `\\n`. A line ends only at `\\n`, as in git."""
    return io.StringIO(text).readlines()
