"""Tests that each role in a run is given the number of the run's issue."""

from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    DocReview,
    doc_reviewer_turn,
    doc_to_check,
    fake_github,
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
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

SPEC = "docs/functional-spec.md"
TO_CHECK = "The item says 7 tiles, and the issue's comments may settle another count."
EVIDENCE = "The issue tool read the run's issue. Its last comment says 9 tiles."
NAMED = f"issue #{ISSUE_NUMBER}"


def fact_checker_turn() -> RoleTurn:
    """The fact checker settles R1-1 as important."""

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
            "still_open": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FACT_CHECKER, turn)


def fix_validator_turn() -> RoleTurn:
    """The fix validator accepts the answer to R1-1."""

    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "1 accepted, 0 not accepted.",
            "verdicts": [
                {
                    "finding_id": "R1-1",
                    "accepted": True,
                    "reason": "The spec item now says 9 tiles.",
                }
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FIX_VALIDATOR, turn)


def test_each_role_in_a_run_gets_the_issues_number(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7 tiles.\n"}, "Deal"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            fact_checker_turn(),
            implementer_turn({SPEC: "# Functional spec\n\nDeal 9 tiles.\n"}, "Fix"),
            fix_validator_turn(),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"), rounds=1)

    assert not roles.turns
    first_implementer_prompt = roles.prompts_of(IMPLEMENTER.name)[0]
    # TR-22.
    assert NAMED in first_implementer_prompt
    [quality_prompt] = roles.prompts_of(QUALITY_REVIEWER)
    [doc_prompt] = roles.prompts_of(DOC_REVIEWER)
    # TR-21.
    assert NAMED in quality_prompt
    assert NAMED in doc_prompt
    [fact_checker_prompt] = roles.prompts_of(FACT_CHECKER)
    # TR-50.
    assert NAMED in fact_checker_prompt
    [fix_validator_prompt] = roles.prompts_of(FIX_VALIDATOR)
    # TR-439-1.
    assert NAMED in fix_validator_prompt
    # TR-467-1: the answer changed the spec, so the message doesn't say it changed
    # no file.
    assert "The answer changed no file." not in fix_validator_prompt
