import asyncio
import json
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
    BlueprintNotPassed,
    BlueprintReady,
    PlannerQuestions,
    PlanningAborted,
    PlanningContext,
    PlanningOutcome,
    plan_blueprint,
)
from software_factory.loop.settings import project_settings
from software_factory.roles.doc_reviewer import DOC_REVIEWER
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
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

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
IMPORTANT = "The blueprint adds an export command the issue doesn't ask for."
LATER_NIT = "The new line says 'tile' where the rest says 'map tile'."
DECLINE_REASON = "The export command is the issue's third criterion."
TO_OWNER = "Only the owner can choose where the tiles are kept."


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
    roles: ScriptedQuery, remote: Path, home: Path, planning_list: Path | None = None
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
        issue_tool=fake_issue_tool(()),
        pull_request_tool=fake_pull_request_tool(()),
        home=home,
        planning_list=planning_list,
    )
    return asyncio.run(plan_blueprint(context))


def test_findings_of_a_second_review_that_passed_go_to_the_planner_with_no_third(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review([finding(IMPORTANT, "important")])),
            doc_reviewer_turn(),
            planner_turn(
                finished([HOW_LONG], [answer("P1-1", taken=True)]), blueprint=ANSWERED
            ),
            reviewer_turn(review([finding(LATER_NIT, "nit")], verdict="passed")),
            doc_reviewer_turn(),
            planner_turn(finished([HOW_LONG], [answer("P2-1", taken=True)])),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-11.
    given = roles.prompts_of(PLANNER)
    assert len(given) == 3
    assert LATER_NIT in given[2]
    assert "P2-1" in given[2]
    # FR-406-17.
    assert isinstance(outcome, BlueprintReady)
    assert len(roles.prompts_of(PLAN_REVIEWER)) == 2


def test_second_review_that_doesnt_pass_ends_the_loop(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review([finding(IMPORTANT, "important")])),
            doc_reviewer_turn(),
            planner_turn(
                finished(
                    [HOW_LONG], [answer("P1-1", taken=False, reason=DECLINE_REASON)]
                )
            ),
            reviewer_turn(
                review(
                    [finding(LATER_NIT, "nit")],
                    verdict="to_owner",
                    to_owner_reason=TO_OWNER,
                )
            ),
            doc_reviewer_turn(),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-15.
    assert isinstance(outcome, BlueprintNotPassed)
    assert outcome.reason == TO_OWNER
    # FR-406-11: the planner doesn't get the findings of a review that didn't pass.
    assert len(roles.prompts_of(PLANNER)) == 2
    # FR-406-34: the loop hands back each finding the planner didn't get, for the
    # comment.
    [not_given] = outcome.not_given
    assert LATER_NIT in not_given.text
    # FR-406-33.
    assert [d.model_dump() for d in outcome.decisions] == [HOW_LONG]


def test_planner_questions_after_a_review_end_the_loop(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review([finding(IMPORTANT, "important")])),
            doc_reviewer_turn(),
            planner_turn(questions(QUESTION)),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-6.
    assert isinstance(outcome, PlannerQuestions)
    assert outcome.questions == [QUESTION]
    assert len(roles.prompts_of(PLAN_REVIEWER)) == 1
    # FR-406-33: the decisions of the planner's last finished result.
    assert [d.model_dump() for d in outcome.decisions] == [HOW_LONG]


@pytest.mark.parametrize(
    "answers",
    [
        pytest.param([], id="a finding left out"),
        pytest.param(
            [answer("P1-1", taken=False)],
            id="an important finding declined with no reason",
        ),
    ],
)
def test_planner_answer_that_doesnt_answer_each_finding_aborts_its_job(
    pull_request_remote: Path, tmp_path: Path, answers: list[JsonValue]
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review([finding(IMPORTANT, "important")])),
            doc_reviewer_turn(),
            planner_turn(finished([HOW_LONG], answers)),
            reviewer_turn(review(verdict="passed")),
            doc_reviewer_turn(),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-12, FR-406-24.
    assert isinstance(outcome, PlanningAborted)
    assert "P1-1" in outcome.reason


def test_run_folder_keeps_each_result_the_planner_and_plan_reviewer_hand_back(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    results: Mapping[str, dict[str, JsonValue]] = {
        "planned": finished([HOW_LONG]),
        "first review": review([finding(IMPORTANT, "important")]),
        "answered": finished(
            [HOW_LONG], [answer("P1-1", taken=False, reason=DECLINE_REASON)]
        ),
        "second review": review(verdict="passed"),
    }
    roles = ScriptedQuery(
        [
            planner_turn(results["planned"], blueprint=FINISHED),
            reviewer_turn(results["first review"]),
            doc_reviewer_turn(),
            planner_turn(results["answered"]),
            reviewer_turn(results["second review"]),
            doc_reviewer_turn(),
        ]
    )
    planning_list = tmp_path / "planning.jsonl"

    plan(roles, pull_request_remote, tmp_path / "home", planning_list)

    # FR-406-27.
    lines = planning_list.read_text(encoding="utf-8").splitlines()
    entries = [json.loads(line) for line in lines]
    entries = [e for e in entries if e["role"] != DOC_REVIEWER]
    assert [e["role"] for e in entries] == [
        PLANNER,
        PLAN_REVIEWER,
        PLANNER,
        PLAN_REVIEWER,
    ]
    assert [e["result"] for e in entries] == list(results.values())


def test_run_folder_keeps_a_result_with_which_the_planner_stops(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    stopped: dict[str, JsonValue] = {
        "status": "stopped",
        "reason": "The blueprint's file couldn't be read.",
        "questions": [],
        "blueprint": None,
        "answers": [],
    }
    roles = ScriptedQuery([planner_turn(stopped)])
    planning_list = tmp_path / "planning.jsonl"

    plan(roles, pull_request_remote, tmp_path / "home", planning_list)

    # FR-406-27.
    lines = planning_list.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line) for line in lines] == [
        {"role": PLANNER, "result": stopped}
    ]
