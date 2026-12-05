"""Tests of the prompt cache life each role of a run starts with."""

from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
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
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

CACHE_TTL = "CLAUDE_CODE_PROMPT_CACHE_TTL"
SPEC = "docs/functional-spec.md"
TO_CHECK = "The item says 7 tiles, and the issue's comments may settle another count."


def fact_checker_turn() -> RoleTurn:
    """The fact checker marks the finding to check R1-1 important."""

    def turn(_: Path) -> list[RawMessage]:
        settled: JsonValue = {
            "finding_id": "R1-1",
            "label": "F6",
            "label_reason": "The change wrote 7, and the issue settles another count.",
            "mark": "important",
            "evidence": "The issue tool read #7. Its last comment says 9 tiles.",
        }
        result: JsonValue = {
            "status": "done",
            "reason": "Checked each finding.",
            "settled": [settled],
            "still_open": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FACT_CHECKER, turn)


def test_each_role_sets_the_prompt_cache_life_for_whether_its_resumed(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7 tiles.\n"}, "Deal"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            fact_checker_turn(),
            implementer_turn({SPEC: "# Functional spec\n\nDeal 9 tiles.\n"}, "Fix"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    # The run started every role, and resumed the implementer once.
    assert {call.role for call in roles.calls} == {
        IMPLEMENTER.name,
        QUALITY_REVIEWER,
        DOC_REVIEWER,
        FACT_CHECKER,
        FIX_VALIDATOR,
    }
    assert len(roles.options_of(IMPLEMENTER.name)) == 2
    # TD-410-1: every call of every role sets it.
    for call in roles.calls:
        assert call.options.env.get(CACHE_TTL) in {"5m", "1h"}, call.role
    # TD-410-1: the implementer is resumed, so it gets the 1-hour cache.
    for options in roles.options_of(IMPLEMENTER.name):
        assert options.env[CACHE_TTL] == "1h"
    # TD-410-1: the workflow never resumes the reviewers, the fact checker or the fix
    # validator, so they get the 5-minute cache.
    for role in (QUALITY_REVIEWER, DOC_REVIEWER, FACT_CHECKER, FIX_VALIDATOR):
        for options in roles.options_of(role):
            assert options.env[CACHE_TTL] == "5m", role
