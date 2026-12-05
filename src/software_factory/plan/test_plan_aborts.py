from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.loop.conftest import DocReview, doc_finding, doc_reviewer_turn
from software_factory.loop.planning import PlanningAborted
from software_factory.plan.test_plan import (
    BLUEPRINT,
    DRAFT,
    FINISHED,
    HEAD_BRANCH,
    HOW_LONG,
    IMPORTANT,
    STOP_REASON,
    open_pull_request,
    planner_result,
    planner_turn,
    reviewer_turn,
    start_plan,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

PRE_EXISTING = "An older spec item cites an ID that no item has."


def test_planner_that_stops_ends_the_plan_and_says_why(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    roles = ScriptedQuery(
        [
            planner_turn(
                planner_result("stopped", reason=STOP_REASON), blueprint=FINISHED
            )
        ]
    )

    plan = start_plan(github, roles, remote, tmp_path / "home")

    # FR-406-24.
    assert isinstance(plan.outcome, PlanningAborted)
    assert STOP_REASON in plan.outcome.reason
    # FR-406-25.
    printed = plan.printed()
    assert "The blueprint isn't ready." in printed
    assert STOP_REASON in printed
    # FR-406-32.
    pushed = run_git("show", f"refs/heads/{HEAD_BRANCH}:{BLUEPRINT}", cwd=remote)
    assert pushed == FINISHED.rstrip("\n")


def test_abort_after_a_review_keeps_what_the_plan_had(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    roles = ScriptedQuery(
        [
            planner_turn(planner_result("finished"), blueprint=FINISHED),
            reviewer_turn([IMPORTANT]),
            doc_reviewer_turn(
                DocReview(findings=[doc_finding("pre_existing", PRE_EXISTING)])
            ),
            planner_turn(planner_result("stopped", reason=STOP_REASON)),
        ]
    )

    plan = start_plan(github, roles, remote, tmp_path / "home")

    # FR-406-24.
    assert isinstance(plan.outcome, PlanningAborted)
    assert STOP_REASON in plan.outcome.reason
    # FR-406-33, FR-406-34: an aborted plan keeps the planner's decisions and the
    # findings it didn't get, for the comment.
    assert [d.decision for d in plan.outcome.decisions] == [HOW_LONG["decision"]]
    [not_given] = plan.outcome.not_given
    assert PRE_EXISTING in not_given.text
