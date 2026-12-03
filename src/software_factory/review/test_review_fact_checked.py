"""Tests of which findings the review command's fact checker checks, and where a
finding it settles goes."""

import json
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    DocReview,
    doc_question,
    doc_reviewer_turn,
    doc_to_check,
    finding,
    quality_reviewer_turn,
)
from software_factory.review.review import NOTHING_TO_FIX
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


def dropping_fact_checker_turn(finding_id: str) -> RoleTurn:
    """The fact checker makes the finding a dropped candidate."""
    result: JsonValue = {
        "status": "done",
        "reason": "Checked each finding.",
        "settled": [
            {
                "finding_id": finding_id,
                "label": "D1",
                "label_reason": "The issue's comments settled the tile count.",
                "mark": "dropped",
                "evidence": EVIDENCE,
            }
        ],
        "still_open": [],
    }
    return RoleTurn(FACT_CHECKER, lambda _: [result_message(structured_output=result)])


def test_fact_checker_checks_only_the_findings_to_check_labeled_v1(
    author: Path, remote: Path
) -> None:
    roles = ScriptedQuery(
        [
            quality_reviewer_turn([finding("to_check", "The test file may be wrong.")]),
            doc_reviewer_turn(
                DocReview(
                    to_check=[doc_to_check("The tile count may be unsettled.")],
                    questions=[doc_question("How many tiles?")],
                )
            ),
            dropping_fact_checker_turn("R1-2"),
        ]
    )

    start_review(open_pull_request(author), roles, remote)

    [prompt] = roles.prompts_of(FACT_CHECKER)
    # FR-116, FR-110: only R1-2, the V1 finding, not the F1 or the V2 one.
    assert "### R1-2," in prompt
    assert "### R1-1," not in prompt
    assert "### R1-3," not in prompt


def test_finding_the_fact_checker_drops_is_on_the_comment_and_in_the_run_folder(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            quality_reviewer_turn([]),
            doc_reviewer_turn(
                DocReview(to_check=[doc_to_check("The tile count may be unsettled.")])
            ),
            dropping_fact_checker_turn("R1-1"),
        ]
    )
    github = open_pull_request(author)
    review_list = tmp_path / "reviews.jsonl"

    printed = start_review(github, roles, remote, review_list).printed()

    [comment] = github.comments[PR_ID]
    _, to_check, settled = comment.split("## ")[1:4]
    # FR-113.
    assert NOTHING_TO_FIX in printed
    assert "R1-1" not in to_check
    # FR-115, FR-118.
    assert "labeled V1 by its review and D1 by the fact checker" in settled
    assert EVIDENCE in settled
    entries = [json.loads(line) for line in review_list.read_text().splitlines()]
    # FR-63.
    assert entries[-1]["checker"] == FACT_CHECKER
    assert entries[-1]["reviewers"] == {"R1-1": "doc reviewer"}
    assert entries[-1]["result"]["settled"][0]["mark"] == "dropped"
