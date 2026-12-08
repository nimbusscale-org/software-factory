"""Tests of a run's round with the fact checker."""

from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import (
    DocReview,
    board_status,
    doc_finding,
    doc_reviewer_turn,
    doc_to_check,
    fake_github,
    finding,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

SPEC = "docs/functional-spec.md"
TO_CHECK = "The item says 7 tiles, and the issue's comments may settle another count."
ACCEPTANCE_TEST = "tests/test_deal.py"
ACCEPTANCE_TEST_PROBLEM = "The acceptance test counts 6 tiles."
EVIDENCE = "The issue tool read #7. Its last comment says: 'Each player gets 9 tiles.'"


def settled(finding_id: str, label: str, mark: str) -> JsonValue:
    return {
        "finding_id": finding_id,
        "label": label,
        "label_reason": "The change wrote the count, and the issue settles another.",
        "mark": mark,
        "evidence": EVIDENCE,
    }


def fact_checker_turn(
    settled_findings: Sequence[JsonValue],
    status: str = "done",
    reason: str = "Checked each finding.",
) -> RoleTurn:
    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": status,
            "reason": reason,
            "settled": list(settled_findings),
            "still_open": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FACT_CHECKER, turn)


def test_finding_to_check_the_fact_checker_marks_important_goes_to_the_implementer(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7 tiles.\n"}, "Deal"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(
                DocReview(
                    findings=[
                        doc_finding(
                            "to_check", ACCEPTANCE_TEST_PROBLEM, ACCEPTANCE_TEST
                        )
                    ],
                    to_check=[doc_to_check(TO_CHECK)],
                )
            ),
            fact_checker_turn([settled("R1-2", "F6", "important")]),
            implementer_turn({SPEC: "# Functional spec\n\nDeal 9 tiles.\n"}, "Fix"),
            accepting_fix_validator_turn(["R1-2"]),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    [prompt] = roles.prompts_of(FACT_CHECKER)
    # FR-601-1: the V1 finding, and not the F6 one, whose label doesn't name a fact
    # outside the repo.
    assert "R1-2" in prompt
    assert TO_CHECK in prompt
    assert ACCEPTANCE_TEST_PROBLEM not in prompt
    order = [call.role for call in roles.calls]
    first_reviews = max(order.index(QUALITY_REVIEWER), order.index(DOC_REVIEWER))
    answer = [p for p, role in enumerate(order) if role == IMPLEMENTER.name][1]
    # FR-601-1: after the round's reviews, before the implementer gets any finding.
    assert first_reviews < order.index(FACT_CHECKER) < answer
    [_, answer_prompt] = roles.prompts_of(IMPLEMENTER.name)
    # FR-113, FR-23.
    assert "### R1-2, an important finding" in answer_prompt
    # FR-114.
    assert EVIDENCE in answer_prompt
    assert not roles.turns
    [check_prompt] = roles.prompts_of(FIX_VALIDATOR)
    # FR-113, FR-440-1: the fix validator checks the answer to it.
    assert "R1-2" in check_prompt


def test_finding_to_check_the_fact_checker_drops_doesnt_hold_the_pr(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7 tiles.\n"}, "Deal"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            fact_checker_turn([settled("R1-1", "D1", "dropped")]),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-113, FR-23: the round has no important finding, so the implementer gets
    # none of its findings.
    assert len(roles.prompts_of(IMPLEMENTER.name)) == 1
    # FR-113, FR-603-2: no finding to check is left, so the PR has nothing for the owner
    # to settle.
    assert board_status(github) == "In review"


def test_fact_checker_that_stops_ends_the_run(remote: Path, tmp_path: Path) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7 tiles.\n"}, "Deal"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            fact_checker_turn(
                [], status="stopped", reason="The issue tool failed: a timeout."
            ),
        ]
    )
    github = fake_github()

    # FR-80, TR-31.
    with pytest.raises(RunEndedError, match="The issue tool failed: a timeout"):
        start_run(services(github, roles, remote, tmp_path / "home"))

    assert not github.pull_requests


def test_finding_the_fact_checker_drops_isnt_given_to_the_implementer(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7 tiles.\n"}, "Deal"),
            quality_reviewer_turn([finding("important", "The deal skips a player.")]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            fact_checker_turn([settled("R1-2", "D1", "dropped")]),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    assert not roles.turns
    [_, answer_prompt] = roles.prompts_of(IMPLEMENTER.name)
    # FR-113, FR-23: the dropped finding counts as a dropped candidate, so the
    # implementer gets only the important finding.
    assert "### R1-1, an important finding" in answer_prompt
    assert "R1-2" not in answer_prompt
    assert TO_CHECK not in answer_prompt
