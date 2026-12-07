"""Tests that a run gets one round of reviews, and that no setting changes that."""

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.loop.admission import RunRefusedError
from software_factory.loop.command import parse_request
from software_factory.loop.conftest import (
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    push_settings,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.fake_comment_check import flagging_no_comment
from software_factory.roles.doc_reviewer import DOC_REVIEWER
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

SKIPS_PLAYER = "The deal skips the last player."


def fix_validator_accepts(finding_id: str) -> RoleTurn:
    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each answer.",
            "verdicts": [
                {
                    "finding_id": finding_id,
                    "accepted": True,
                    "reason": "The fix deals to every player.",
                }
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FIX_VALIDATOR, turn)


def run_whose_fix_changes_a_file() -> ScriptedQuery:
    """The implementer's work, a round with one important finding, R1-1, and the
    implementer's fix of it, which changes a file.

    It also has a turn for each reviewer that a second round would use, so a run that
    starts one ends on the asserts rather than on a missing turn.
    """
    return ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([finding("important", SKIPS_PLAYER)]),
            doc_reviewer_turn(),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            fix_validator_accepts("R1-1"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )


def test_run_gets_one_round_when_the_fix_changes_a_file(
    remote: Path, tmp_path: Path
) -> None:
    roles = run_whose_fix_changes_a_file()
    github = fake_github()

    run = services(github, roles, remote, tmp_path / "home")

    start_run(replace(run, comment_check_query=flagging_no_comment))

    order = [call.role for call in roles.calls]
    # FR-444-6: the comment check flags no comment, so the round starts right after the
    # implementer's work.
    assert order[0] == IMPLEMENTER.name
    assert sorted(order[1:3]) == sorted([QUALITY_REVIEWER, DOC_REVIEWER])
    # FR-458-1, FR-61: each reviewer reviews the run's work once, in its one round.
    assert len(roles.prompts_of(QUALITY_REVIEWER)) == 1
    assert len(roles.prompts_of(DOC_REVIEWER)) == 1
    # FR-458-1: the implementer's fix gets no round of its own.
    assert order[3:] == [IMPLEMENTER.name, FIX_VALIDATOR]
    assert len(github.pull_requests) == 1


def test_project_setting_rounds_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_settings(author, "rounds = 2\n")
    roles = run_whose_fix_changes_a_file()
    github = fake_github()

    # FR-458-1, FR-26: the project has no rounds setting, so one that sets it is
    # refused.
    with pytest.raises(RunRefusedError, match=r"setting that isn't valid\. rounds:"):
        start_run(services(github, roles, remote, tmp_path / "home"))

    assert roles.calls == []


def test_run_command_refuses_a_number_of_rounds() -> None:
    # FR-458-1: the run command has no setting for the number of rounds.
    with pytest.raises(SystemExit):
        parse_request(["example-org/example-repo", "7", "--rounds", "2"])
