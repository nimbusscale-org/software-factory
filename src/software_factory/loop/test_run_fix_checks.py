"""Tests of a run's checks of the implementer's answers to its last round's important
findings, by the fix validator."""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    board_status,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    issue_comments,
    push_files,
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
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

SKIPS_PLAYER = "The deal skips the last player."
WRONG_COUNT = "The deal hands out 6 tiles, not 7."
UNSEEDED = "The shuffle isn't seeded."
DECLINE_REASON = "The issue says a game has at most 4 players, so none is skipped."
STILL_SKIPS = "The fix still skips the last player when there are 4 players."
STILL_SKIPS_AGAIN = "The second fix skips the first player when there are 4 players."
ACCEPTED = "The fix handles every case the finding covers."

# `make check` fails while BROKEN.md is there.
BREAKABLE_MAKEFILE = (
    "setup:\n\t@true\n\n"
    "check:\n\t@if test -f BROKEN.md; then echo 'BROKEN.md is there'; exit 1; fi\n\n"
    "test:\n\t@true\n"
)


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
                    "reason": ACCEPTED if rejected is None else rejected,
                }
                for finding_id, rejected in verdicts.items()
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FIX_VALIDATOR, turn)


def first_round() -> list[RoleTurn]:
    """The implementer's work, then a round whose review finds 2 important findings,
    R1-1 and R1-2, and a nit, R1-3."""
    return [
        implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
        quality_reviewer_turn(
            [
                finding("important", SKIPS_PLAYER),
                finding("important", WRONG_COUNT),
                finding("nit", UNSEEDED),
            ]
        ),
        doc_reviewer_turn(),
    ]


def roles_in_order(roles: ScriptedQuery) -> list[str]:
    return [call.role for call in roles.calls]


def test_fix_validator_checks_the_answer_to_each_important_finding(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *first_round(),
            implementer_turn(
                {"TILES.md": "Dealt tiles\n"},
                "Deal to every player",
                declined=[("R1-2", DECLINE_REASON)],
            ),
            fix_validator_turn({"R1-1": None, "R1-2": None}),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"), rounds=1)

    assert not roles.turns
    # FR-440-1: after the implementer's answer to the round's findings.
    assert roles_in_order(roles)[-2:] == [IMPLEMENTER.name, FIX_VALIDATOR]
    [prompt] = roles.prompts_of(FIX_VALIDATOR)
    # FR-440-1: each of the round's important findings, and not its nit.
    assert "R1-1" in prompt
    assert SKIPS_PLAYER in prompt
    assert "R1-2" in prompt
    assert WRONG_COUNT in prompt
    assert DECLINE_REASON in prompt
    assert "R1-3" not in prompt
    assert UNSEEDED not in prompt
    # FR-104: the fix validator accepted each answer, so no finding to check holds the
    # PR.
    assert len(github.pull_requests) == 1
    assert board_status(github) == "In review"


def test_fix_validator_checks_the_answer_once_it_passes_the_check_step(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": BREAKABLE_MAKEFILE})
    roles = ScriptedQuery(
        [
            *first_round(),
            implementer_turn(
                {"TILES.md": "Dealt tiles\n", "BROKEN.md": "x\n"},
                "Deal to every player",
            ),
            implementer_turn({"BROKEN.md": None}, "Remove the broken file"),
            fix_validator_turn({"R1-1": None, "R1-2": None}),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"), rounds=1)

    assert not roles.turns
    order = roles_in_order(roles)
    implementer_calls = [p for p, role in enumerate(order) if role == IMPLEMENTER.name]
    # FR-440-1: the answer failed the check step, so the fix validator started only
    # after the try that passed it.
    assert len(implementer_calls) == 3
    assert order.index(FIX_VALIDATOR) > implementer_calls[2]
    assert len(roles.prompts_of(FIX_VALIDATOR)) == 1


def test_answer_not_accepted_goes_back_to_the_implementer_and_is_checked_again(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *first_round(),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            fix_validator_turn({"R1-1": STILL_SKIPS, "R1-2": None}),
            implementer_turn({"TILES.md": "Dealt to all\n"}, "Deal to all 4 players"),
            fix_validator_turn({"R1-1": None}),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"), rounds=1)

    assert not roles.turns
    implementer_prompts = roles.prompts_of(IMPLEMENTER.name)
    assert len(implementer_prompts) == 3
    given_back = implementer_prompts[2]
    # FR-440-4: the finding whose answer it didn't accept, with its reason, and not
    # the one it accepted.
    assert "R1-1" in given_back
    assert SKIPS_PLAYER in given_back
    assert STILL_SKIPS in given_back
    assert "R1-2" not in given_back
    assert WRONG_COUNT not in given_back
    first_check, second_check = roles.prompts_of(FIX_VALIDATOR)
    # FR-440-5: the fix validator checks the answer to each finding it gave back.
    assert "R1-1" in second_check
    assert SKIPS_PLAYER in second_check
    assert "R1-2" not in second_check
    assert "R1-2" in first_check
    order = roles_in_order(roles)
    # FR-440-5: the second check comes after the implementer's second answer.
    assert order[-2:] == [IMPLEMENTER.name, FIX_VALIDATOR]
    # FR-104: the second check accepted it, so no finding to check holds the PR.
    assert board_status(github) == "In review"


def test_answer_still_not_accepted_becomes_a_finding_to_check(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *first_round(),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            fix_validator_turn({"R1-1": STILL_SKIPS, "R1-2": None}),
            implementer_turn({"TILES.md": "Dealt to all\n"}, "Deal to all 4 players"),
            fix_validator_turn({"R1-1": STILL_SKIPS_AGAIN}),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"), rounds=1)

    assert not roles.turns
    # FR-440-6: the fix validator gives a finding back only once.
    assert len(roles.prompts_of(IMPLEMENTER.name)) == 3
    assert len(roles.prompts_of(FIX_VALIDATOR)) == 2
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    [waits] = issue_comments(github)
    # FR-440-6, FR-29: a finding to check holds the PR for the owner.
    assert board_status(github) == "Needs attention"
    # FR-440-6, FR-30, FR-76: listed with the fix validator's reason as what to
    # check.
    assert "R1-1" in comment
    assert STILL_SKIPS_AGAIN in comment
    assert "R1-1" in waits
    assert STILL_SKIPS_AGAIN in waits
    # FR-440-6: the finding it accepted isn't one to check.
    assert "R1-2" not in waits


def test_run_folder_keeps_what_each_check_handed_back(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *first_round(),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            fix_validator_turn({"R1-1": STILL_SKIPS, "R1-2": None}),
            implementer_turn({"TILES.md": "Dealt to all\n"}, "Deal to all 4 players"),
            fix_validator_turn({"R1-1": None}),
        ]
    )
    review_list = tmp_path / "reviews.jsonl"
    run_services = services(fake_github(), roles, remote, tmp_path / "home")

    start_run(replace(run_services, review_list=review_list), rounds=1)

    assert not roles.turns
    entries = [json.loads(line) for line in review_list.read_text().splitlines()]
    checks = [e for e in entries if e.get("checker") == FIX_VALIDATOR]
    # FR-448-2: a line for each check, with the verdicts it handed back.
    assert [
        [(v["finding_id"], v["accepted"], v["reason"]) for v in c["result"]["verdicts"]]
        for c in checks
    ] == [
        [("R1-1", False, STILL_SKIPS), ("R1-2", True, ACCEPTED)],
        [("R1-1", True, ACCEPTED)],
    ]
