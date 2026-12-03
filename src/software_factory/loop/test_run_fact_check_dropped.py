"""Tests of the findings from earlier rounds that a reviewer gets, after the fact
checker drops one of its findings to check."""

from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    DocReview,
    doc_reviewer_turn,
    doc_to_check,
    fake_github,
    finding,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

SPEC = "docs/functional-spec.md"
TO_CHECK = "The blueprint is retired, but issue #12 may still be open."
EVIDENCE = "The issue tool read #12, whose state is CLOSED."


def dropping_fact_checker_turn(finding_id: str) -> RoleTurn:
    """The fact checker drops the finding with `finding_id`."""

    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Settled 1 finding, and dropped it.",
            "settled": [
                {
                    "finding_id": finding_id,
                    "label": "D1",
                    "label_reason": "Issue #12 is closed, so the claim is false.",
                    "mark": "dropped",
                    "evidence": EVIDENCE,
                }
            ],
            "still_open": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FACT_CHECKER, turn)


def heading_of(finding_id: str, prompt: str) -> str | None:
    """The heading line of the finding with `finding_id` in `prompt`, if it has one."""
    for line in prompt.splitlines():
        if line.startswith(f"### {finding_id},"):
            return line
    return None


def test_reviewer_gets_its_earlier_finding_the_fact_checker_dropped(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7 tiles.\n"}, "Deal"),
            quality_reviewer_turn([finding("important", "The deal skips a player.")]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            dropping_fact_checker_turn("R1-2"),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"), rounds=2)

    assert not roles.turns
    [_, doc_prompt] = roles.prompts_of(DOC_REVIEWER)
    heading = heading_of("R1-2", doc_prompt)
    # The new technical requirement: the dropped finding is among the doc reviewer's
    # earlier findings, and says the fact checker dropped it.
    assert heading is not None
    assert heading.endswith("dropped by the fact checker")
    assert TO_CHECK in doc_prompt
    # The owner's decision: the mark only, without the fact checker's evidence.
    assert EVIDENCE not in doc_prompt
    [_, quality_prompt] = roles.prompts_of(QUALITY_REVIEWER)
    # TR-21: a reviewer gets only its own earlier findings.
    assert heading_of("R1-2", quality_prompt) is None
    [_, answer_prompt] = roles.prompts_of(IMPLEMENTER.name)
    # FR-113: a dropped finding still isn't given to the implementer.
    assert TO_CHECK not in answer_prompt
