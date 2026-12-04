from pathlib import Path

from software_factory.loop.plan_comment import plan_comment
from software_factory.roles.planner import Plan

GITHUB_STANDARDS = Path(__file__).parents[3] / "plugin/skills/standards/github.md"


def first_line(unsettled_reason: str | None) -> str:
    comment = plan_comment(
        plan=Plan(approach="Draw the tiles.", decisions=[], test_files=[]),
        spec_diff="",
        declined=[],
        unsettled_reason=unsettled_reason,
    )
    return comment.splitlines()[0]


def test_github_standards_give_the_plan_comments_first_line_for_each_plan_state() -> (
    None
):
    standards = GITHUB_STANDARDS.read_text(encoding="utf-8")

    # TD-65: a session settles a plan by editing the plan comment's first line, so the
    # standards give each first line as the workflow writes and reads it.
    assert first_line(None) in standards
    assert first_line("Only the owner can choose the file format.") in standards
