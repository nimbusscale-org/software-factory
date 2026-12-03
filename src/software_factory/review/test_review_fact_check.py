"""Tests of the review command with the fact checker."""

from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    DocReview,
    doc_reviewer_turn,
    doc_to_check,
    quality_reviewer_turn,
)
from software_factory.review.test_review import open_pull_request, start_review
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

SETTLED_PROBLEM = "The tile count may not be the one the issue's comments settled."
OPEN_PROBLEM = "The parser may not read the answer the new prompt asks for."
EVIDENCE = "The issue tool read #7. Its last comment says: 'Each player gets 9 tiles.'"
OPEN_WHAT_TO_CHECK = (
    "Run the new prompt once with `claude -p`, and see whether the parser reads it."
)


def fact_checker_turn() -> RoleTurn:
    """The fact checker settles R1-1 as important, and leaves R1-2 open."""

    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each finding.",
            "settled": [
                {
                    "finding_id": "R1-1",
                    "label": "F6",
                    "label_reason": "The change wrote a count the issue doesn't.",
                    "mark": "important",
                    "evidence": EVIDENCE,
                }
            ],
            "still_open": [
                {
                    "finding_id": "R1-2",
                    "tried": "Read the prompt and the parser.",
                    "why_open": "Only a call to Claude shows what the model writes.",
                    "what_to_check": OPEN_WHAT_TO_CHECK,
                }
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FACT_CHECKER, turn)


def review_with_findings_to_check(author: Path, remote: Path) -> tuple[str, str]:
    """Reviews a PR whose doc review reports two V1 findings. Hands back the fact
    checker's prompt and what the review command prints."""
    roles = ScriptedQuery(
        [
            quality_reviewer_turn([]),
            doc_reviewer_turn(
                DocReview(
                    to_check=[doc_to_check(SETTLED_PROBLEM), doc_to_check(OPEN_PROBLEM)]
                )
            ),
            fact_checker_turn(),
        ]
    )

    printed = start_review(open_pull_request(author), roles, remote).printed()

    assert not roles.turns
    [prompt] = roles.prompts_of(FACT_CHECKER)
    return prompt, printed


def test_fact_checker_checks_the_reviews_findings_to_check(
    author: Path, remote: Path
) -> None:
    prompt, printed = review_with_findings_to_check(author, remote)

    # FR-116.
    assert SETTLED_PROBLEM in prompt
    assert OPEN_PROBLEM in prompt
    # FR-113, FR-48: the finding it marked important is printed for the author.
    assert "### R1-1, an important finding" in printed
    # FR-114.
    assert EVIDENCE in printed


def test_prints_each_finding_the_fact_checker_leaves_open(
    author: Path, remote: Path
) -> None:
    _, printed = review_with_findings_to_check(author, remote)

    # FR-117.
    assert "R1-2" in printed
    assert OPEN_WHAT_TO_CHECK in printed


def test_fact_checker_gets_the_body_of_the_issue_the_pr_closes(
    author: Path, remote: Path
) -> None:
    prompt, _ = review_with_findings_to_check(author, remote)

    # TR-26.
    assert "The game needs tiles." in prompt
    assert "I added the tiles" not in prompt
