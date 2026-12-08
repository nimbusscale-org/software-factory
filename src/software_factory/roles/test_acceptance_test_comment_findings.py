"""Tests that the reviewers mark a problem in an acceptance test's comment line like any
other, and send only a problem in its other lines to the owner."""

import re
from pathlib import Path

import pytest

ROLES = Path(__file__).parent


def reviewer_views() -> list[Path]:
    """The view file of each role that's given the review rubric: the reviewers and the
    fact checker."""
    return [
        path
        for path in sorted(ROLES.glob("*.view.md"))
        if "# Review rubric" in path.read_text(encoding="utf-8")
    ]


def acceptance_test_paragraphs(text: str) -> list[str]:
    """Each paragraph of `text` that's about acceptance tests, on one line."""
    paragraphs = [" ".join(part.split()) for part in re.split(r"\n\s*\n", text)]
    return [
        part
        for part in paragraphs
        if re.search(r"acceptance test", part, re.IGNORECASE)
    ]


@pytest.mark.parametrize("path", reviewer_views(), ids=lambda path: path.name)
def test_each_reviewer_is_told_about_an_acceptance_tests_comment_lines(
    path: Path,
) -> None:
    paragraphs = acceptance_test_paragraphs(path.read_text(encoding="utf-8"))

    # FR-598-1: only a problem in a line that isn't a comment line goes to the
    # owner, so the prompt's text on acceptance tests sets comment lines apart.
    assert paragraphs
    assert any(
        re.search(r"comment lines?\b", part, re.IGNORECASE) for part in paragraphs
    ), path.name


@pytest.mark.parametrize("path", reviewer_views(), ids=lambda path: path.name)
def test_no_reviewer_is_told_only_the_owner_fixes_a_comment_line(path: Path) -> None:
    paragraphs = acceptance_test_paragraphs(path.read_text(encoding="utf-8"))
    owner_only = [
        part
        for part in paragraphs
        if re.search(r"only the owner can", part, re.IGNORECASE)
        and not re.search(r"comment lines?\b", part, re.IGNORECASE)
    ]

    # FR-598-1: the implementer fixes a problem in an acceptance test's comment
    # line, so no reviewer is told, with no word on comment lines, that only the
    # owner can fix a problem in an acceptance test.
    assert owner_only == [], path.name
