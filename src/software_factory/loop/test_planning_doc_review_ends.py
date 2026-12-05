import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.loop.conftest import (
    doc_finding,
    doc_question,
    doc_to_check,
    push_files,
    push_files_to,
)
from software_factory.loop.planning import (
    BlueprintNotPassed,
    BlueprintReady,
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
    from collections.abc import Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

HEAD_BRANCH = "blueprint-routes"
BLUEPRINT = "docs/blueprints/routes.md"
DRAFT = "# Routes\n\nHow a route is drawn is open.\n"
FINISHED = DRAFT + "\nA route is drawn as a line.\n"
ANSWERED = FINISHED + "\nA route the map hides isn't drawn.\n"
LATER_ON_BASE = "docs/later.md"
ISSUE = PullRequestIssue(number=4421, body="Draw each route on the map.")

PLANNER_SESSION = "planner-session"
REVIEWER_SESSION = "plan-reviewer-session"

HOW_DRAWN: dict[str, JsonValue] = {
    "about": "How a route is drawn is open.",
    "unclear": "How a route is drawn.",
    "decision": "As a line.",
}
IMPORTANT = "The blueprint draws routes the issue doesn't ask for."
DOC_IMPORTANT = "The new spec item has no ID."
DOC_NIT = "The blueprint's last line repeats the one before it."
DOC_TO_CHECK = "The blueprint says the map already hides routes; check that it does."
DOC_UNCLEAR = "Whether a route's line has a width the owner picked."
TO_OWNER = "Only the owner can choose which routes are drawn."
DECLINE_REASON = "The spec item gets its ID when its issue is opened."


@pytest.fixture
def pull_request_remote(author: Path, remote: Path) -> Path:
    """The remote, with the PR's head branch holding the draft blueprint, and a later
    commit on the base branch."""
    run_git("switch", "--quiet", "--create", HEAD_BRANCH, cwd=author)
    push_files_to(author, {BLUEPRINT: DRAFT}, HEAD_BRANCH)
    run_git("switch", "--quiet", "main", cwd=author)
    push_files(author, {LATER_ON_BASE: "Merged later.\n"})
    return remote


def finished(answers: Sequence[JsonValue] = ()) -> dict[str, JsonValue]:
    return {
        "status": "finished",
        "reason": "",
        "questions": [],
        "blueprint": {"decisions": [HOW_DRAWN]},
        "answers": list(answers),
    }


def answer(finding_id: str, *, taken: bool, reason: str = "") -> JsonValue:
    return {"finding_id": finding_id, "taken": taken, "reason": reason}


def finding(problem: str, mark: str) -> JsonValue:
    return {
        "problem": problem,
        "reasons": "The issue asks only for the routes.",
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


def doc_review(
    findings: Sequence[JsonValue] = (),
    to_check: Sequence[JsonValue] = (),
    questions: Sequence[JsonValue] = (),
) -> dict[str, JsonValue]:
    return {
        "status": "done",
        "reason": "Done.",
        "findings": list(findings),
        "mismatches": [],
        "to_check": list(to_check),
        "questions": list(questions),
        "dropped": [],
    }


def planner_turn(
    result: dict[str, JsonValue], blueprint: str | None = None
) -> RoleTurn:
    """The planner writes `blueprint` over the blueprint, and hands back `result`."""

    def play(cwd: Path) -> list[RawMessage]:
        if blueprint is not None:
            (cwd / BLUEPRINT).write_text(blueprint, encoding="utf-8")
        return [result_message(structured_output=result, session_id=PLANNER_SESSION)]

    return RoleTurn(PLANNER, play)


def reviewer_turn(result: dict[str, JsonValue]) -> RoleTurn:
    def play(_: Path) -> list[RawMessage]:
        return [result_message(structured_output=result, session_id=REVIEWER_SESSION)]

    return RoleTurn(PLAN_REVIEWER, play)


def doc_turn(result: dict[str, JsonValue]) -> RoleTurn:
    def play(cwd: Path) -> list[RawMessage]:
        return [result_message(structured_output=result, session_id=str(cwd))]

    return RoleTurn(DOC_REVIEWER, play)


def plan(roles: ScriptedQuery, remote: Path, home: Path) -> PlanningOutcome:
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
    )
    return asyncio.run(plan_blueprint(context))


def first_review_answered() -> list[RoleTurn]:
    """The planner finishes the blueprint, the plan reviewer reports an important
    finding, the doc reviewer reports none, and the planner takes the finding."""
    return [
        planner_turn(finished(), blueprint=FINISHED),
        reviewer_turn(review([finding(IMPORTANT, "important")])),
        doc_turn(doc_review()),
        planner_turn(finished([answer("P1-1", taken=True)]), blueprint=ANSWERED),
    ]


def test_doc_reviewers_important_finding_in_the_second_review_goes_to_the_planner(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *first_review_answered(),
            reviewer_turn(review(verdict="passed")),
            doc_turn(doc_review([doc_finding("important", DOC_IMPORTANT)])),
            planner_turn(finished([answer("D2-1", taken=True)])),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-11.
    given = roles.prompts_of(PLANNER)
    assert len(given) == 3
    assert DOC_IMPORTANT in given[2]
    assert "D2-1" in given[2]
    # FR-406-17: no third review.
    assert isinstance(outcome, BlueprintReady)
    assert len(roles.prompts_of(PLAN_REVIEWER)) == 2
    assert len(roles.prompts_of(DOC_REVIEWER)) == 2


def test_doc_reviewers_nits_alone_in_the_second_review_dont_go_to_the_planner(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *first_review_answered(),
            reviewer_turn(review(verdict="passed")),
            doc_turn(doc_review([doc_finding("nit", DOC_NIT)])),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-11, FR-406-17.
    assert isinstance(outcome, BlueprintReady)
    assert len(roles.prompts_of(PLANNER)) == 2
    # FR-406-34.
    [not_given] = outcome.not_given
    assert not_given.reviewer == DOC_REVIEWER
    assert DOC_NIT in not_given.text


def test_doc_reviewers_findings_dont_go_to_the_planner_when_the_plan_isnt_passed(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *first_review_answered(),
            reviewer_turn(review(verdict="to_owner", to_owner_reason=TO_OWNER)),
            doc_turn(doc_review([doc_finding("important", DOC_IMPORTANT)])),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-15.
    assert isinstance(outcome, BlueprintNotPassed)
    assert outcome.reason == TO_OWNER
    # FR-406-11.
    assert len(roles.prompts_of(PLANNER)) == 2
    # FR-406-34.
    [not_given] = outcome.not_given
    assert not_given.reviewer == DOC_REVIEWER
    assert DOC_IMPORTANT in not_given.text


@pytest.mark.parametrize(
    ("doc_result", "problem"),
    [
        pytest.param(doc_review(to_check=[doc_to_check(DOC_TO_CHECK)]), DOC_TO_CHECK),
        pytest.param(doc_review(questions=[doc_question(DOC_UNCLEAR)]), DOC_UNCLEAR),
    ],
    ids=["a finding to check", "a question"],
)
def test_planner_declines_a_doc_reviewers_finding_to_check_with_a_reason(
    pull_request_remote: Path,
    tmp_path: Path,
    doc_result: dict[str, JsonValue],
    problem: str,
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(finished(), blueprint=FINISHED),
            reviewer_turn(review()),
            doc_turn(doc_result),
            planner_turn(
                finished([answer("D1-1", taken=False, reason=DECLINE_REASON)])
            ),
            reviewer_turn(review(verdict="passed")),
            doc_turn(doc_review()),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-11.
    given = roles.prompts_of(PLANNER)[1]
    assert problem in given
    assert "D1-1" in given
    # FR-406-12, FR-406-22.
    assert isinstance(outcome, BlueprintReady)
    [declined] = outcome.declined
    assert declined.reviewer == DOC_REVIEWER
    assert declined.finding_id == "D1-1"
    assert problem in declined.text
    assert declined.reason == DECLINE_REASON


@pytest.mark.parametrize(
    ("doc_result", "answers"),
    [
        pytest.param(
            doc_review([doc_finding("important", DOC_IMPORTANT)]),
            [],
            id="a doc reviewer's finding left out",
        ),
        pytest.param(
            doc_review([doc_finding("important", DOC_IMPORTANT)]),
            [answer("D1-1", taken=False)],
            id="an important finding declined with no reason",
        ),
        pytest.param(
            doc_review(to_check=[doc_to_check(DOC_TO_CHECK)]),
            [answer("D1-1", taken=False)],
            id="a finding to check declined with no reason",
        ),
        pytest.param(
            doc_review([doc_finding("important", DOC_IMPORTANT)]),
            [answer("D1-1", taken=True), answer("D1-1", taken=True)],
            id="a finding answered twice",
        ),
    ],
)
def test_planner_answer_that_doesnt_answer_each_doc_finding_aborts_its_job(
    pull_request_remote: Path,
    tmp_path: Path,
    doc_result: dict[str, JsonValue],
    answers: list[JsonValue],
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(finished(), blueprint=FINISHED),
            reviewer_turn(review()),
            doc_turn(doc_result),
            planner_turn(finished(answers)),
            reviewer_turn(review(verdict="passed")),
            doc_turn(doc_review()),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-12, FR-406-24.
    assert isinstance(outcome, PlanningAborted)
    assert "D1-1" in outcome.reason
