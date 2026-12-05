"""A fake fix validator's turn, for tests of a run."""

from typing import TYPE_CHECKING

from software_factory.roles.fake_agent_sdk import RoleTurn, result_message
from software_factory.roles.fix_validator import FIX_VALIDATOR

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage


def accepting_fix_validator_turn(finding_ids: Sequence[str]) -> RoleTurn:
    """The fix validator accepts the implementer's answer to each finding in
    `finding_ids`."""

    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Accepted each answer.",
            "verdicts": [
                {
                    "finding_id": finding_id,
                    "accepted": True,
                    "reason": "The answer solves the finding's problem.",
                }
                for finding_id in finding_ids
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FIX_VALIDATOR, turn)
