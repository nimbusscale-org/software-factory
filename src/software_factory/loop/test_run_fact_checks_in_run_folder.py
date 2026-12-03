"""Tests that a run keeps the fact checker's calls in the run folder, not on GitHub."""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    DocReview,
    board_status,
    doc_reviewer_turn,
    doc_to_check,
    fake_github,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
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

SPEC = "docs/functional-spec.md"
EVIDENCE = "The issue tool read #7. Its last comment says: 'Each player gets 9 tiles.'"


def settled(finding_id: str, label: str, mark: str) -> JsonValue:
    return {
        "finding_id": finding_id,
        "label": label,
        "label_reason": "The change wrote the count, and the issue settles another.",
        "mark": mark,
        "evidence": EVIDENCE,
    }


def fact_checker_turn() -> RoleTurn:
    """The fact checker drops R1-1, makes R1-2 a nit and leaves R1-3 to check."""
    result: JsonValue = {
        "status": "done",
        "reason": "Checked each finding.",
        "settled": [
            settled("R1-1", "D1", "dropped"),
            settled("R1-2", "N2", "nit"),
            settled("R1-3", "F3", "to_check"),
        ],
        "still_open": [],
    }
    return RoleTurn(FACT_CHECKER, lambda _: [result_message(structured_output=result)])


def test_run_keeps_the_fact_checkers_calls_in_the_run_folder_only(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7 tiles.\n"}, "Deal"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(
                DocReview(
                    to_check=[
                        doc_to_check("The tile count may be unsettled."),
                        doc_to_check("The deal's order may be unsettled."),
                        doc_to_check("The test's tile count may be wrong."),
                    ]
                )
            ),
            fact_checker_turn(),
        ]
    )
    github = fake_github()
    review_list = tmp_path / "reviews.jsonl"
    run_services = services(github, roles, remote, tmp_path / "home")

    start_run(replace(run_services, review_list=review_list))

    assert not roles.turns
    [opened] = github.pull_requests
    [pr_comment] = github.comments[opened.id]
    # FR-89: the comment lists none of the fact checker's calls, and none of its
    # evidence.
    assert "Findings the fact checker settled" not in pr_comment
    assert EVIDENCE not in pr_comment
    assert "R1-1" not in pr_comment
    # FR-25.
    assert "R1-2" in pr_comment
    # FR-30.
    assert "R1-3" in pr_comment
    # FR-29.
    assert board_status(github) == "Needs attention"
    [issue_comment] = github.comments[github.issue(ISSUE_NUMBER).id]
    # FR-76: the finding to check is there, without the fact checker's evidence.
    assert "R1-3" in issue_comment
    assert EVIDENCE not in issue_comment
    entries = [json.loads(line) for line in review_list.read_text().splitlines()]
    # FR-63: the run folder keeps each call, with its evidence.
    [check] = [entry for entry in entries if entry.get("checker") == FACT_CHECKER]
    assert [s["evidence"] for s in check["result"]["settled"]] == [EVIDENCE] * 3
