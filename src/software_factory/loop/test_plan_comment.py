import asyncio
import re

import pytest

from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.loop.plan_comment import (
    DeclinedPoint,
    PlanComment,
    PlanCommentTooLongError,
    PlanState,
    plan_comment,
    read_plan,
)
from software_factory.roles.planner import Plan, PlanDecision

ISSUE_NUMBER = 7
SETTLED_LINE = "<!-- software-factory plan: settled --> **Plan state: settled.**"
UNSETTLED_LINE = "<!-- software-factory plan: unsettled --> **Plan state: unsettled.**"

SPEC_DIFF = """\
--- a/docs/functional-spec.md
+++ b/docs/functional-spec.md
@@ -1,3 +1,4 @@
+**FR-151.** The board shall show each tile, as in ````tile```` blocks.
 **FR-1.** The game shall have tiles.
"""


def a_plan() -> Plan:
    return Plan(
        approach="Draw each tile from the tile list, in the order the list gives.",
        decisions=[
            PlanDecision(
                about="Show each tile on the board.",
                unclear="What the board shows when the tile list is empty.",
                decision="It shows an empty board, with no error.",
            )
        ],
        test_files=["tests/test_tiles_shown.py"],
    )


def declined() -> list[DeclinedPoint]:
    return [
        DeclinedPoint(
            point="Draw the tiles in a random order.",
            reason="The issue asks for the order the list gives.",
        )
    ]


def read(github: FakeGitHub) -> PlanComment | None:
    return asyncio.run(read_plan(github, REPO, ISSUE_NUMBER))


def github_with_comments(*bodies: str) -> FakeGitHub:
    github = FakeGitHub(issues=[FakeIssue(ISSUE_NUMBER, "Add the tiles", "Tiles.")])
    github.comments[github.issue(ISSUE_NUMBER).id] = list(bodies)
    return github


def test_plan_comment_holds_the_plan_and_the_points_the_planner_declined() -> None:
    comment = plan_comment(
        plan=a_plan(),
        spec_diff=SPEC_DIFF,
        declined=declined(),
        unsettled_reason=None,
    )

    # FR-151, TD-65.
    assert comment.splitlines()[0] == SETTLED_LINE
    assert "Draw each tile from the tile list" in comment
    assert "What the board shows when the tile list is empty." in comment
    assert "It shows an empty board, with no error." in comment
    assert "Draw the tiles in a random order." in comment
    assert "The issue asks for the order the list gives." in comment


def test_plan_comment_fences_the_diff_past_any_run_of_backticks_in_it() -> None:
    comment = plan_comment(
        plan=a_plan(),
        spec_diff=SPEC_DIFF,
        declined=[],
        unsettled_reason=None,
    )

    # FR-151: the diff is in the comment whole, in a code block that its own run of
    # four backticks can't close.
    fenced = re.compile(
        r"(?m)^(`{5,})[^`\n]*\n" + re.escape(SPEC_DIFF.rstrip("\n")) + r"\n\1$"
    )
    assert fenced.search(comment)


def test_unsettled_plan_comment_says_why() -> None:
    reason = "The plan needs a new file format, which only the owner can choose."

    comment = plan_comment(
        plan=a_plan(),
        spec_diff="",
        declined=declined(),
        unsettled_reason=reason,
    )

    # FR-151, TD-65.
    assert comment.splitlines()[0] == UNSETTLED_LINE
    # FR-152.
    assert reason in comment


def test_plan_comment_longer_than_github_allows_is_an_error() -> None:
    plan = a_plan().model_copy(update={"approach": "Draw the tiles. " * 5000})

    # FR-153: an error, not a comment cut short.
    with pytest.raises(PlanCommentTooLongError):
        plan_comment(plan=plan, spec_diff="", declined=[], unsettled_reason=None)


def test_issue_with_no_plan_comment_has_no_plan() -> None:
    github = github_with_comments(
        "Looks good to me.",
        f"The plan comment's first line reads like this:\n{SETTLED_LINE}",
    )

    # TD-65: only a comment whose first line holds the marker is a plan comment.
    assert read(github) is None


def test_settled_plan_reads_as_settled() -> None:
    comment = plan_comment(
        plan=a_plan(), spec_diff=SPEC_DIFF, declined=[], unsettled_reason=None
    )
    github = github_with_comments("Looks good to me.", comment)

    plan = read(github)

    # TD-65, FR-129.
    assert plan is not None
    assert plan.state == PlanState.SETTLED
    assert plan.body == comment


def test_unsettled_plan_reads_as_unsettled() -> None:
    comment = plan_comment(
        plan=a_plan(),
        spec_diff="",
        declined=[],
        unsettled_reason="Only the owner can choose the file format.",
    )
    github = github_with_comments(comment)

    plan = read(github)

    # TD-65, FR-127.
    assert plan is not None
    assert plan.state == PlanState.UNSETTLED


def test_plan_a_session_settled_by_editing_the_first_line_reads_as_settled() -> None:
    comment = plan_comment(
        plan=a_plan(),
        spec_diff="",
        declined=[],
        unsettled_reason="Only the owner can choose the file format.",
    )
    first_line, rest = comment.split("\n", 1)
    edited = first_line.replace("unsettled", "settled") + "\n" + rest
    github = github_with_comments(edited)

    plan = read(github)

    # TD-65: the marker is the plan state, so a session settles a plan by editing the
    # first line alone.
    assert plan is not None
    assert plan.state == PlanState.SETTLED
