"""Tests of F9 and N7 in the review rubric, and in the view files that show it."""

import re
from pathlib import Path

PROMPTS = Path(__file__).parent.parent / "prompts"
RUBRIC_FILE = PROMPTS / "review-rubric.md"
ROLES = Path(__file__).parent
F9_ROW = (
    "| F9 | Fix | A code comment or a Why misleads a reader who believes it, or a"
    " comment only repeats the code |"
)
N7_ROW = (
    "| N7 | Note | A code comment breaks a comment standard, but misleads no reader"
    " and holds no copy |"
)


def label_rows(text: str, label: str) -> list[str]:
    """Each row of a label table in `text` whose first cell is `label`."""
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip().startswith(f"| {label} |")
    ]


def entry(rubric: str, label: str, next_marker: str) -> str:
    """The rubric's entry for `label`, from its bold heading to `next_marker`."""
    start = rubric.index(f"**{label}: ")
    return rubric[start : rubric.index(next_marker, start)]


def test_f9_names_a_comment_that_misleads_or_only_repeats_the_code() -> None:
    rubric = RUBRIC_FILE.read_text(encoding="utf-8")
    f9 = entry(rubric, "F9", "**F10: ")
    heading = f9[: f9.index(".**") + 3]

    # FR-596-1, TD-27: F9, a problem that isn't minor, is a comment that misleads a
    # reader, or only repeats the code. A true fact about other code isn't F9.
    assert label_rows(rubric, "F9") == [F9_ROW]
    assert "misleads a reader who believes it" in heading
    assert "only repeats" in heading
    assert "other code" not in heading


def test_a_rule_comment_that_names_the_wrong_spec_item_stays_f9() -> None:
    rubric = RUBRIC_FILE.read_text(encoding="utf-8")
    f9 = entry(rubric, "F9", "**F10: ")

    # FR-596-1, TD-27: F9, a problem that isn't minor, covers a test's rule comment
    # that names the wrong spec item, so it's marked as important, not as a nit.
    assert "rule comment" in f9


def test_n7_stays_and_no_longer_makes_every_comment_on_other_code_f9() -> None:
    rubric = RUBRIC_FILE.read_text(encoding="utf-8")
    n7 = entry(rubric, "N7", "\n## ")

    # FR-596-1, TD-27: N7, a minor problem, covers a true fact about other code that
    # misleads no one.
    assert label_rows(rubric, "N7") == [N7_ROW]
    assert not re.search(r"states a fact about other code,\s+which is F9\.", n7)


def test_each_view_file_that_shows_the_rubric_shows_the_narrower_f9() -> None:
    views = [
        path
        for path in sorted(ROLES.glob("*.view.md"))
        if "# Review rubric" in path.read_text(encoding="utf-8")
    ]

    # CS-6: each view file shows the rubric as the role's prompt gives it.
    assert views
    for path in views:
        assert label_rows(path.read_text(encoding="utf-8"), "F9") == [F9_ROW], path.name
