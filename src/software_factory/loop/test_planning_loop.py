import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.loop.conftest import (
    SeenReviewCopies,
    doc_reviewer_turn,
    push_files,
    push_files_to,
)
from software_factory.loop.planning import (
    BlueprintReady,
    PlannerQuestions,
    PlanningAborted,
    PlanningContext,
    PlanningOutcome,
    plan_blueprint,
)
from software_factory.loop.settings import project_settings
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PLANNER, PullRequestIssue
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage
    from software_factory.roles.workflow_tool import WorkflowTool

HEAD_BRANCH = "blueprint-tile-cache"
BLUEPRINT = "docs/blueprints/tile-cache.md"
DRAFT = "# The tile cache\n\nCache each map tile. How long a tile stays is open.\n"
FINISHED = DRAFT + "\nA tile stays in the cache for a day.\n"
ANSWERED = FINISHED + "\nThe cache drops a tile the map no longer shows.\n"
# A file merged into the base branch after the PR's head branch branched off it.
LATER_ON_BASE = "docs/later.md"
LATER_TEXT = "Merged after the blueprint's branch began.\n"
ISSUE = PullRequestIssue(
    number=4417, body="Cache each map tile the board draws, so it loads once."
)

PLANNER_SESSION = "planner-session"
REVIEWER_SESSION = "plan-reviewer-session"

QUESTION = "Which store keeps the tiles: the disk or the browser's cache?"
HOW_LONG: dict[str, JsonValue] = {
    "about": "How long a tile stays is open.",
    "unclear": "How long a tile stays in the cache.",
    "decision": "A day, as long as the map keeps its data.",
}
DROPPED: dict[str, JsonValue] = {
    "about": "Cache each map tile.",
    "unclear": "What happens to a tile the map no longer shows.",
    "decision": "The cache drops it.",
}
IMPORTANT = "The blueprint adds an export command the issue doesn't ask for."
NIT = "Phase 2 calls the same file by two names."
DECLINE_REASON = "The export command is the issue's third criterion."


@pytest.fixture
def pull_request_remote(author: Path, remote: Path) -> Path:
    """The remote, with the PR's head branch holding the draft blueprint, and a later
    commit on the base branch."""
    run_git("switch", "--quiet", "--create", HEAD_BRANCH, cwd=author)
    push_files_to(author, {BLUEPRINT: DRAFT}, HEAD_BRANCH)
    run_git("switch", "--quiet", "main", cwd=author)
    push_files(author, {LATER_ON_BASE: LATER_TEXT})
    return remote


def finished(
    decisions: Sequence[JsonValue], answers: Sequence[JsonValue] = ()
) -> dict[str, JsonValue]:
    return {
        "status": "finished",
        "reason": "",
        "questions": [],
        "blueprint": {"decisions": list(decisions)},
        "answers": list(answers),
    }


def questions(*asked: str) -> dict[str, JsonValue]:
    return {
        "status": "questions",
        "reason": "",
        "questions": list(asked),
        "blueprint": None,
        "answers": [],
    }


def answer(finding_id: str, *, taken: bool, reason: str = "") -> JsonValue:
    return {"finding_id": finding_id, "taken": taken, "reason": reason}


def finding(problem: str, mark: str) -> JsonValue:
    return {
        "problem": problem,
        "reasons": "The issue asks only for the cache.",
        "suggested_approach": None,
        "mark": mark,
    }


def review(
    findings: Sequence[JsonValue] = (),
    verdict: str | None = None,
    to_owner_reason: str | None = None,
) -> dict[str, JsonValue]:
    return {
        "status": "done",
        "reason": "",
        "findings": list(findings),
        "verdict": verdict,
        "to_owner_reason": to_owner_reason,
    }


def planner_turn(
    result: dict[str, JsonValue],
    blueprint: str | None = None,
    seen: list[str] | None = None,
) -> RoleTurn:
    """The planner keeps the blueprint as its copy holds it in `seen`, writes
    `blueprint` over it, and hands back `result`."""

    def play(cwd: Path) -> list[RawMessage]:
        if seen is not None:
            seen.append((cwd / BLUEPRINT).read_text(encoding="utf-8"))
        if blueprint is not None:
            (cwd / BLUEPRINT).write_text(blueprint, encoding="utf-8")
        return [result_message(structured_output=result, session_id=PLANNER_SESSION)]

    return RoleTurn(PLANNER, play)


def reviewer_turn(
    result: dict[str, JsonValue], seen: SeenReviewCopies | None = None
) -> RoleTurn:
    """The plan reviewer keeps a copy of its copy in `seen`, and hands back
    `result`."""

    def play(cwd: Path) -> list[RawMessage]:
        if seen is not None:
            seen.keep(cwd, "plan-review")
        return [result_message(structured_output=result, session_id=REVIEWER_SESSION)]

    return RoleTurn(PLAN_REVIEWER, play)


def plan(
    roles: ScriptedQuery,
    remote: Path,
    home: Path,
    issue_tool: WorkflowTool | None = None,
) -> PlanningOutcome:
    context = PlanningContext(
        remote=Remote(str(remote)),
        head_branch=HEAD_BRANCH,
        base_branch="main",
        blueprint=BLUEPRINT,
        issue=ISSUE,
        settings=project_settings(None),
        runner=RoleRunner(roles),
        role_users=FAKE_ROLE_USERS,
        issue_tool=issue_tool or fake_issue_tool(()),
        pull_request_tool=fake_pull_request_tool(()),
        home=home,
    )
    return asyncio.run(plan_blueprint(context))


def test_planner_questions_end_the_loop_with_no_review(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    seen: list[str] = []
    roles = ScriptedQuery([planner_turn(questions(QUESTION), seen=seen)])

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-6.
    assert isinstance(outcome, PlannerQuestions)
    assert outcome.questions == [QUESTION]
    assert roles.prompts_of(PLAN_REVIEWER) == []
    # TR-406-1: the planner's copy is the PR's head branch.
    assert seen == [DRAFT]


def test_first_review_with_no_finding_makes_the_blueprint_ready(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    seen = SeenReviewCopies(tmp_path / "seen")
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review(), seen=seen),
            doc_reviewer_turn(),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-8.
    [message] = roles.prompts_of(PLAN_REVIEWER)
    # TR-406-2: the issue's number and body, and the blueprint's path.
    assert str(ISSUE.number) in message
    assert ISSUE.body in message
    assert BLUEPRINT in message
    # TR-406-2: the PR's changes since its head branch branched off its base branch,
    # with the planner's changes.
    assert "Cache each map tile. How long a tile stays is open." in message
    assert "A tile stays in the cache for a day." in message
    assert LATER_TEXT.strip() not in message
    # TR-406-2: its copy is the PR's head branch with the planner's changes, and its
    # git history.
    [copy] = seen.copies
    assert (copy / BLUEPRINT).read_text(encoding="utf-8") == FINISHED
    history = run_git("log", "--format=%s", cwd=copy)
    assert f"Change {HEAD_BRANCH}" in history
    # FR-406-16.
    assert isinstance(outcome, BlueprintReady)
    assert len(roles.prompts_of(PLANNER)) == 1
    # FR-406-33: the loop hands back the planner's decisions, for the comment.
    assert [d.model_dump() for d in outcome.decisions] == [HOW_LONG]


def test_planner_gets_the_plan_reviewers_nit_when_it_raised_only_nits(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review([finding(NIT, "nit")])),
            doc_reviewer_turn(),
            planner_turn(finished([HOW_LONG], [answer("P1-1", taken=False)])),
            reviewer_turn(review(verdict="passed")),
            doc_reviewer_turn(),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-11.
    given = roles.prompts_of(PLANNER)[1]
    assert NIT in given
    assert "P1-1" in given
    # FR-406-12: a nit the planner declines needs no reason. FR-406-17.
    assert isinstance(outcome, BlueprintReady)
    # FR-406-22: the loop hands back each finding the planner declined, for the
    # comment.
    [declined] = outcome.declined
    assert NIT in declined.text


def test_planner_answers_and_the_plan_reviewer_reviews_a_second_time(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    seen = SeenReviewCopies(tmp_path / "seen")
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review([finding(IMPORTANT, "important")])),
            doc_reviewer_turn(),
            planner_turn(
                finished(
                    [HOW_LONG, DROPPED],
                    [answer("P1-1", taken=False, reason=DECLINE_REASON)],
                ),
                blueprint=ANSWERED,
            ),
            reviewer_turn(review(verdict="passed"), seen=seen),
            doc_reviewer_turn(),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-11.
    assert IMPORTANT in roles.prompts_of(PLANNER)[1]
    # FR-406-13.
    reviews = roles.prompts_of(PLAN_REVIEWER)
    assert len(reviews) == 2
    # TR-406-2: the planner's answers to its findings, and its copy with the
    # planner's changes.
    assert DECLINE_REASON in reviews[1]
    [copy] = seen.copies
    assert (copy / BLUEPRINT).read_text(encoding="utf-8") == ANSWERED
    # TD-406-3.
    assert roles.options_of(PLANNER)[1].resume == PLANNER_SESSION
    # TD-406-4.
    assert roles.options_of(PLAN_REVIEWER)[1].resume == REVIEWER_SESSION
    # FR-406-17.
    assert isinstance(outcome, BlueprintReady)
    # FR-406-33: the decisions of the planner's last result, for the comment.
    assert [d.model_dump() for d in outcome.decisions] == [HOW_LONG, DROPPED]
    # FR-406-22.
    [declined] = outcome.declined
    assert IMPORTANT in declined.text
    assert declined.reason == DECLINE_REASON


def test_second_review_that_gives_no_verdict_aborts_the_plan_reviewers_job(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review([finding(IMPORTANT, "important")])),
            doc_reviewer_turn(),
            planner_turn(finished([HOW_LONG], [answer("P1-1", taken=True)])),
            reviewer_turn(review()),
            doc_reviewer_turn(),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-14, FR-406-24.
    assert isinstance(outcome, PlanningAborted)
    assert "no verdict in its second review" in outcome.reason


def test_planner_result_with_a_failed_tool_call_ends_the_loop_and_is_pushed(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    tool = fake_issue_tool(())

    def play(cwd: Path) -> list[RawMessage]:
        tool.failures.append(RuntimeError("GitHub didn't answer."))
        (cwd / BLUEPRINT).write_text(FINISHED, encoding="utf-8")
        result = finished([HOW_LONG])
        return [result_message(structured_output=result, session_id=PLANNER_SESSION)]

    roles = ScriptedQuery([RoleTurn(PLANNER, play)])

    outcome = plan(roles, pull_request_remote, tmp_path / "home", tool)

    # FR-406-24.
    assert isinstance(outcome, PlanningAborted)
    assert "GitHub didn't answer." in outcome.reason
    # FR-406-32.
    pushed = run_git("show", f"{HEAD_BRANCH}:{BLUEPRINT}", cwd=pull_request_remote)
    assert pushed == FINISHED
