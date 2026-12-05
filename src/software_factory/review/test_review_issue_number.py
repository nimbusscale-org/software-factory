"""Tests that the review command gives each role the number of the issue the PR
closes."""

from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    DocReview,
    doc_reviewer_turn,
    doc_to_check,
    quality_reviewer_turn,
)
from software_factory.review.test_review import open_pull_request, start_review
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

TO_CHECK = "The tile count may not be the one the issue's comments settled."
NAMED = f"issue #{ISSUE_NUMBER}"


def open_fact_checker_turn() -> RoleTurn:
    """The fact checker leaves R1-1 open."""

    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Left 1 finding open.",
            "settled": [],
            "still_open": [
                {
                    "finding_id": "R1-1",
                    "tried": "Read the spec and the issue's body.",
                    "why_open": "The count was settled in a session, not on GitHub.",
                    "what_to_check": "Ask the owner how many tiles each player gets.",
                }
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FACT_CHECKER, turn)


def test_each_role_gets_the_number_of_the_issue_the_pr_closes(
    author: Path, remote: Path
) -> None:
    roles = ScriptedQuery(
        [
            quality_reviewer_turn([]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            open_fact_checker_turn(),
        ]
    )

    start_review(open_pull_request(author), roles, remote)

    assert not roles.turns
    [quality_prompt] = roles.prompts_of(QUALITY_REVIEWER)
    [doc_prompt] = roles.prompts_of(DOC_REVIEWER)
    [fact_checker_prompt] = roles.prompts_of(FACT_CHECKER)
    # TR-26.
    assert NAMED in quality_prompt
    assert NAMED in doc_prompt
    assert NAMED in fact_checker_prompt
