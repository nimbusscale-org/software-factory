from typing import TYPE_CHECKING

from software_factory.loop.conftest import DocReview, doc_finding, doc_reviewer_turn
from software_factory.plan.test_plan import (
    BLUEPRINT,
    DRAFT,
    FINISHED,
    HOW_LONG,
    QUESTION,
    STOP_REASON,
    TO_OWNER_REASON,
    open_pull_request,
    planner_result,
    planner_turn,
    reviewer_turn,
    start_plan,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.plan.plan import Plan

READY = "The blueprint is ready."
NOT_READY = "The blueprint isn't ready."

FIRST_NIT = "The blueprint's title doesn't say it's about the map's tiles."
SECOND_NIT = "A sentence in the blueprint's opening runs past three clauses."
EXPORT_PROBLEM = "The blueprint adds an export command the issue doesn't ask for."
DECLINE_REASON = "The issue's Why asks for the export, so it stays."
EXPORT_FINDING: JsonValue = {
    "problem": EXPORT_PROBLEM,
    "reasons": "The issue asks only for the cache.",
    "suggested_approach": None,
    "mark": "important",
}
DECLINED: JsonValue = {"finding_id": "P1-1", "taken": False, "reason": DECLINE_REASON}


def posted_comment(github: FakeGitHub, plan: Plan) -> str:
    """The one comment on the PR, which is the plan's comment."""
    [pull_request] = github.pull_requests
    [comment] = github.comments[pull_request.id]
    assert plan.comment == comment
    assert plan.comment_error is None
    return comment


def has_decision(text: str) -> bool:
    """Whether `text` holds the planner's decision, with the text it's about and what
    was unclear."""
    return all(str(part) in text for part in HOW_LONG.values())


def ready_with_two_doc_nits() -> ScriptedQuery:
    """The plan reviewer finds nothing, and the doc reviewer reports two nits, which
    the planner doesn't get."""
    nits = DocReview(
        findings=[doc_finding("nit", FIRST_NIT), doc_finding("nit", SECOND_NIT)]
    )
    return ScriptedQuery(
        [
            planner_turn(planner_result("finished"), blueprint=FINISHED),
            reviewer_turn(),
            doc_reviewer_turn(nits),
        ]
    )


def test_ready_blueprint_gets_a_comment_with_decisions_and_findings_not_given(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})

    plan = start_plan(github, ready_with_two_doc_nits(), remote, tmp_path / "home")

    # FR-406-18.
    comment = posted_comment(github, plan)
    # FR-406-19.
    assert READY in comment
    assert NOT_READY not in comment
    # FR-406-33.
    assert has_decision(comment)
    # FR-406-34.
    assert FIRST_NIT in comment
    assert SECOND_NIT in comment
    # FR-62.
    assert "doc reviewer" in comment


def test_declined_finding_is_listed_with_its_reason(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    roles = ScriptedQuery(
        [
            planner_turn(planner_result("finished"), blueprint=FINISHED),
            reviewer_turn([EXPORT_FINDING]),
            planner_turn(planner_result("finished", answers=[DECLINED])),
            reviewer_turn(verdict="passed"),
            # The doc reviewer reviews next to each of the plan reviewer's reviews,
            # and finds nothing.
            doc_reviewer_turn(),
            doc_reviewer_turn(),
        ]
    )

    plan = start_plan(github, roles, remote, tmp_path / "home")

    comment = posted_comment(github, plan)
    # FR-406-19.
    assert READY in comment
    # FR-406-22.
    assert EXPORT_PROBLEM in comment
    assert DECLINE_REASON in comment
    # FR-62.
    assert "plan reviewer" in comment


def test_planner_questions_are_in_the_comment(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    roles = ScriptedQuery([planner_turn(planner_result("questions", [QUESTION]))])

    plan = start_plan(github, roles, remote, tmp_path / "home")

    # FR-406-18.
    comment = posted_comment(github, plan)
    # FR-406-19.
    assert NOT_READY in comment
    # FR-406-20.
    assert QUESTION in comment
    # FR-406-33: the decisions the planner made before its questions.
    assert has_decision(comment)


def test_plan_reviewers_reason_is_in_the_comment(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    taken: JsonValue = {"finding_id": "P1-1", "taken": True, "reason": ""}
    roles = ScriptedQuery(
        [
            planner_turn(planner_result("finished"), blueprint=FINISHED),
            reviewer_turn([EXPORT_FINDING]),
            planner_turn(planner_result("finished", answers=[taken])),
            reviewer_turn(verdict="to_owner", to_owner_reason=TO_OWNER_REASON),
            doc_reviewer_turn(),
            doc_reviewer_turn(),
        ]
    )

    plan = start_plan(github, roles, remote, tmp_path / "home")

    # FR-406-18.
    comment = posted_comment(github, plan)
    # FR-406-19.
    assert NOT_READY in comment
    # FR-406-21.
    assert TO_OWNER_REASON in comment


def test_aborted_plan_gets_a_comment(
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

    # FR-406-18: the planner handed back a result, though it stopped.
    comment = posted_comment(github, plan)
    # FR-406-19.
    assert NOT_READY in comment
    # FR-406-33.
    assert has_decision(comment)


def test_comment_that_cant_be_posted_is_printed_with_the_reason(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    github.broken.add("AddComment")

    plan = start_plan(github, ready_with_two_doc_nits(), remote, tmp_path / "home")

    # FR-406-23.
    assert plan.comment_error
    printed = plan.printed()
    assert plan.comment_error in printed
    assert FIRST_NIT in printed
    assert has_decision(printed)
