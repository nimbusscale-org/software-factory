import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import PlanReviewerResult, plan_reviewer
from software_factory.roles.role_result import RoleFailedError
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pydantic import JsonValue

COPY = Path("/work/plan-review")

IMPORTANT: dict[str, JsonValue] = {
    "problem": "The blueprint adds an export command the issue doesn't ask for.",
    "reasons": "The issue asks only for the import command.",
    "suggested_approach": "Leave the export command to its own issue.",
    "mark": "important",
}
NIT: dict[str, JsonValue] = {
    "problem": "Phase 2 calls the same file by two names.",
    "reasons": "A reader may take them for two files.",
    "suggested_approach": None,
    "mark": "nit",
}


def review(
    findings: list[JsonValue],
    verdict: str | None = None,
    to_owner_reason: str | None = None,
) -> dict[str, JsonValue]:
    return {
        "status": "done",
        "reason": "",
        "findings": findings,
        "verdict": verdict,
        "to_owner_reason": to_owner_reason,
    }


def start(*results: dict[str, JsonValue]) -> list[PlanReviewerResult]:
    """Starts the plan reviewer, and resumes it once for each result after the first.

    Hands back the result of each review, in order.
    """
    query = FakeQuery([[result_message(structured_output=r)] for r in results])
    runner = RoleRunner(query)
    definition = plan_reviewer(fake_issue_tool(()), fake_pull_request_tool(()))

    async def run() -> list[PlanReviewerResult]:
        outcome = await runner.start(
            definition, "Review the PR's changes.", COPY, FAKE_ROLE_USERS.plan_reviewer
        )
        handed_back = [outcome.result]
        for _ in results[1:]:
            outcome = await runner.resume(
                outcome, definition, "Review the planner's answers.", COPY
            )
            handed_back.append(outcome.result)
        return handed_back

    return asyncio.run(run())


def test_plan_reviewer_hands_back_each_finding_with_its_reasons_and_approach() -> None:
    [result] = start(review([IMPORTANT, NIT]))

    # FR-406-10.
    assert [f.problem for f in result.findings] == [
        IMPORTANT["problem"],
        NIT["problem"],
    ]
    assert [f.reasons for f in result.findings] == [
        IMPORTANT["reasons"],
        NIT["reasons"],
    ]
    assert [f.suggested_approach for f in result.findings] == [
        IMPORTANT["suggested_approach"],
        None,
    ]
    # FR-406-30.
    assert [f.mark for f in result.findings] == ["important", "nit"]


def mark_enums(schema: JsonValue) -> list[JsonValue]:
    """The `enum` of each `mark` property anywhere in a JSON Schema."""
    found: list[JsonValue] = []
    if isinstance(schema, dict):
        properties = schema.get("properties")
        if isinstance(properties, dict):
            mark = properties.get("mark")
            if isinstance(mark, dict):
                found.append(mark.get("enum"))
        for value in schema.values():
            found += mark_enums(value)
    elif isinstance(schema, list):
        for value in schema:
            found += mark_enums(value)
    return found


def test_plan_reviewers_result_schema_marks_a_finding_important_or_nit() -> None:
    # FR-406-30.
    assert mark_enums(PlanReviewerResult.model_json_schema()) == [["important", "nit"]]


@pytest.mark.parametrize("mark", ["minor", "pre_existing", "to_check", ""])
def test_finding_marked_other_than_important_or_nit_is_refused(mark: str) -> None:
    # FR-406-30.
    with pytest.raises(ValidationError):
        PlanReviewerResult.model_validate(review([{**NIT, "mark": mark}]))


@pytest.mark.parametrize(
    ("verdict", "to_owner_reason"),
    [
        ("passed", None),
        ("to_owner", "Only the owner can choose the file format."),
    ],
)
def test_second_review_hands_back_its_verdict(
    verdict: str, to_owner_reason: str | None
) -> None:
    first, second = start(review([IMPORTANT]), review([NIT], verdict, to_owner_reason))

    # FR-406-14: the first review gives no verdict, and the second passes the changes
    # or sends them to the owner.
    assert first.verdict is None
    assert second.verdict == verdict
    assert second.to_owner_reason == to_owner_reason


def test_verdict_other_than_passed_or_to_owner_is_refused() -> None:
    # FR-406-14.
    with pytest.raises(ValidationError):
        PlanReviewerResult.model_validate(review([], "maybe"))


@pytest.mark.parametrize("to_owner_reason", [None, "", "  "])
def test_changes_sent_to_the_owner_with_no_reason_abort_the_job(
    to_owner_reason: str | None,
) -> None:
    # FR-406-21: without a reason, the comment can't give the plan reviewer's reasons.
    with pytest.raises(RoleFailedError):
        start(review([]), review([], "to_owner", to_owner_reason))


def test_plan_reviewer_that_stopped_aborts_the_job() -> None:
    stopped = {
        **review([]),
        "status": "stopped",
        "reason": "The PR tool answered with an error.",
    }

    # TR-31.
    with pytest.raises(RoleFailedError, match="The PR tool answered with an error"):
        start(stopped)
