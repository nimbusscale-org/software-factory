"""Tests that the review command keeps the fact checker's calls in its run folder,
not on GitHub."""

import json
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    DocReview,
    doc_reviewer_turn,
    doc_to_check,
    quality_reviewer_turn,
)
from software_factory.review.test_review import (
    PR_ID,
    open_pull_request,
    start_review,
)
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

EVIDENCE = "The issue tool read #7, which says 7 tiles."


def settled(finding_id: str, label: str, mark: str) -> JsonValue:
    return {
        "finding_id": finding_id,
        "label": label,
        "label_reason": "The issue's comments settle the tile count.",
        "mark": mark,
        "evidence": EVIDENCE,
    }


def fact_checker_turn() -> RoleTurn:
    """The fact checker drops R1-1 and makes R1-2 a nit."""
    result: JsonValue = {
        "status": "done",
        "reason": "Checked each finding.",
        "settled": [settled("R1-1", "D1", "dropped"), settled("R1-2", "N2", "nit")],
        "still_open": [],
    }
    return RoleTurn(FACT_CHECKER, lambda _: [result_message(structured_output=result)])


def test_review_command_keeps_the_fact_checkers_calls_in_the_run_folder_only(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            quality_reviewer_turn([]),
            doc_reviewer_turn(
                DocReview(
                    to_check=[
                        doc_to_check("The tile count may be unsettled."),
                        doc_to_check("The deal's order may be unsettled."),
                    ]
                )
            ),
            fact_checker_turn(),
        ]
    )
    github = open_pull_request(author)
    review_list = tmp_path / "reviews.jsonl"

    start_review(github, roles, remote, review_list)

    assert not roles.turns
    [comment] = github.comments[PR_ID]
    # FR-49: the comment lists none of the fact checker's calls, and none of its
    # evidence.
    assert "Findings the fact checker settled" not in comment
    assert EVIDENCE not in comment
    assert "R1-1" not in comment
    # FR-49, FR-25.
    assert "R1-2" in comment
    entries = [json.loads(line) for line in review_list.read_text().splitlines()]
    # FR-63: the run folder keeps each call, with its evidence.
    assert entries[-1]["checker"] == FACT_CHECKER
    assert [s["evidence"] for s in entries[-1]["result"]["settled"]] == [EVIDENCE] * 2
