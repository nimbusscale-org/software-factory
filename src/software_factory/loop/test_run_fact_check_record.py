"""Tests of what a run keeps from the fact checker, and of a finding it leaves open."""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    DocReview,
    board_status,
    doc_reviewer_turn,
    doc_to_check,
    fake_github,
    finding,
    implementer_turn,
    open_fact_check_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

SPEC = "docs/functional-spec.md"
TO_CHECK = "The item says 7 tiles, and the issue's comments may settle another count."
WHAT_TO_CHECK = "Read the last comment on issue #7."


def test_finding_the_fact_checker_leaves_open_holds_the_pr(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7 tiles.\n"}, "Deal"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            open_fact_check_turn("R1-1", WHAT_TO_CHECK),
        ]
    )
    github = fake_github()
    review_list = tmp_path / "reviews.jsonl"
    run_services = services(github, roles, remote, tmp_path / "home")

    start_run(replace(run_services, review_list=review_list), rounds=2)

    assert not roles.turns
    # FR-112, FR-107: the finding stays a finding to check, so the round has no
    # important finding, and it's the run's last.
    assert len(roles.prompts_of(IMPLEMENTER.name)) == 1
    # FR-112, FR-29.
    assert board_status(github) == "Needs attention"
    entries = [json.loads(line) for line in review_list.read_text().splitlines()]
    # FR-63: the check's entry comes after the round's reviews, with the findings
    # it was given.
    assert [
        (e["round_number"], e.get("reviewer", e.get("checker"))) for e in entries
    ] == [
        (1, "quality reviewer"),
        (1, "doc reviewer"),
        (1, FACT_CHECKER),
    ]
    assert entries[2]["reviewers"] == {"R1-1": "doc reviewer"}
    assert entries[2]["result"]["still_open"][0]["what_to_check"] == WHAT_TO_CHECK


def test_finding_left_open_is_not_checked_again_in_a_later_round(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7 tiles.\n"}, "Deal"),
            quality_reviewer_turn([finding("important", "The deal skips a player.")]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            open_fact_check_turn("R1-2", WHAT_TO_CHECK),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"), rounds=2)

    assert not roles.turns
    # FR-110: only the findings a round's reviews report are checked, so round 2,
    # whose reviews report none, starts no fact checker.
    assert len(roles.prompts_of(FACT_CHECKER)) == 1
