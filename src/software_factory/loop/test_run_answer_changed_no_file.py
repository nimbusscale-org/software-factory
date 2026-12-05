"""Tests of the fix validator's message when the implementer's answer changes no
file."""

from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fix_validator import FIX_VALIDATOR

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

SKIPS_PLAYER = "The deal skips the last player."
DECLINE_REASON = "The issue says a game has at most 4 players, so none is skipped."
STILL_SKIPS = "The fix still skips the last player when there are 4 players."
CHANGED_NO_FILE = "The answer changed no file."


def fix_validator_turn(verdicts: Mapping[str, str | None]) -> RoleTurn:
    """The fix validator hands back a verdict on each finding in `verdicts`.

    A finding whose reason is None is accepted. Any other is rejected, with that
    reason as what's still wrong.
    """

    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each answer.",
            "verdicts": [
                {
                    "finding_id": finding_id,
                    "accepted": rejected is None,
                    "reason": "The answer holds." if rejected is None else rejected,
                }
                for finding_id, rejected in verdicts.items()
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FIX_VALIDATOR, turn)


def first_round() -> list[RoleTurn]:
    """The implementer's work, then a round whose review finds one important finding,
    R1-1."""
    return [
        implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
        quality_reviewer_turn([finding("important", SKIPS_PLAYER)]),
        doc_reviewer_turn(),
    ]


def test_fix_validator_is_told_when_the_answer_changed_no_file(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *first_round(),
            implementer_turn({}, "Decline", declined=[("R1-1", DECLINE_REASON)]),
            fix_validator_turn({"R1-1": None}),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"), rounds=1)

    assert not roles.turns
    [prompt] = roles.prompts_of(FIX_VALIDATOR)
    # TR-467-1.
    assert CHANGED_NO_FILE in prompt


def test_second_check_is_told_when_the_second_answer_changed_no_file(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *first_round(),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            fix_validator_turn({"R1-1": STILL_SKIPS}),
            implementer_turn({}, "Decline", declined=[("R1-1", DECLINE_REASON)]),
            fix_validator_turn({"R1-1": None}),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"), rounds=1)

    assert not roles.turns
    first_check, second_check = roles.prompts_of(FIX_VALIDATOR)
    # TR-467-1: the first answer changed TILES.md, and the second changed no file.
    assert CHANGED_NO_FILE not in first_check
    assert CHANGED_NO_FILE in second_check
