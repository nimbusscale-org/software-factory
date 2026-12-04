import asyncio

import pytest

from software_factory.github.fake_github import (
    COMMENT_PAGE_SIZE,
    REPO,
    FakeGitHub,
    FakeIssue,
)
from software_factory.loop.plan_comment import (
    PlanComment,
    PlanCommentTooLongError,
    PlanState,
    plan_comment,
    read_plan,
)
from software_factory.roles.planner import Plan

ISSUE_NUMBER = 7
GITHUB_COMMENT_LIMIT = 65536


def a_plan(approach: str = "Draw each tile.") -> Plan:
    return Plan(approach=approach, decisions=[], test_files=[])


def comment_for(unsettled_reason: str | None) -> str:
    return plan_comment(
        plan=a_plan(), spec_diff="", declined=[], unsettled_reason=unsettled_reason
    )


def read(*bodies: str, others: frozenset[str] = frozenset()) -> PlanComment | None:
    """Reads the plan from an issue with these comments, of which another account
    wrote those in `others`."""
    github = FakeGitHub(issues=[FakeIssue(ISSUE_NUMBER, "Add the tiles", "Tiles.")])
    github.comments[github.issue(ISSUE_NUMBER).id] = list(bodies)
    github.others_comments = set(others)
    return asyncio.run(read_plan(github, REPO, ISSUE_NUMBER))


def test_newest_plan_comment_is_the_plan_comment() -> None:
    older = comment_for("Only the owner can choose the file format.")
    newer = comment_for(None)

    plan = read(older, "Looks good to me.", newer)

    # TD-65: when more than one comment holds the marker, the newest is the plan
    # comment.
    assert plan is not None
    assert plan.state == PlanState.SETTLED
    assert plan.body == newer
    # The link is the plan comment's own, so the refusal of a run on an unsettled
    # plan (FR-127) can point the owner to it.
    assert plan.url == f"https://github.com/{REPO}/issues/{ISSUE_NUMBER}#issuecomment-3"


def test_comment_another_account_wrote_is_no_plan_comment() -> None:
    factory_plan = comment_for("Only the owner can choose the file format.")
    others_plan = comment_for(None).replace("Draw each tile.", "Draw no tiles.")

    plan = read(factory_plan, others_plan, others=frozenset({others_plan}))

    # TD-65: only a comment the workflow's own GitHub account wrote is a plan
    # comment, so someone else's comment can't set the plan state.
    assert plan is not None
    assert plan.state == PlanState.UNSETTLED
    assert plan.body == factory_plan
    assert read(others_plan, others=frozenset({others_plan})) is None


def test_plan_comment_past_the_first_page_of_comments_is_read() -> None:
    others = ["Looks good to me."] * COMMENT_PAGE_SIZE

    plan = read(*others, comment_for("Only the owner can choose the file format."))

    # TD-65: every comment on the issue is read, not only the first page.
    assert plan is not None
    assert plan.state == PlanState.UNSETTLED


def test_plan_comment_as_long_as_github_allows_is_written_whole() -> None:
    length = len(comment_for(None))
    approach = "x" * (len("Draw each tile.") + GITHUB_COMMENT_LIMIT - length)

    comment = plan_comment(
        plan=a_plan(approach), spec_diff="", declined=[], unsettled_reason=None
    )

    # FR-153: GitHub allows a comment of up to 65,536 characters.
    assert len(comment) == GITHUB_COMMENT_LIMIT
    with pytest.raises(PlanCommentTooLongError, match=r"65,537 characters long"):
        plan_comment(
            plan=a_plan(approach + "x"),
            spec_diff="",
            declined=[],
            unsettled_reason=None,
        )
