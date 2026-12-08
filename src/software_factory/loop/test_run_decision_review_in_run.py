"""Tests of a run's review, by the decision reviewer, of the disagreements and decisions
the implementer lists, and of what happens to its findings."""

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
from software_factory.roles.decision_reviewer import DECISION_REVIEWER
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
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

SKIPS_PLAYER = "The deal skips the last player."
UNSEEDED = "The shuffle isn't seeded."
STILL_SKIPS = "The fix still skips the last player when there are 4 players."
ACCEPTED = "The fix handles every case the finding covers."
BREAKS_RULE = "The decision deals 9 tiles, and RULE-12 says each player gets 7."
STILL_BREAKS = "The answer still deals 9 tiles to the first player."

DECISION_TEXT = "Each player gets a hand of tiles."
DECISION_UNCLEAR = "The issue doesn't say what happens when the bag runs out."
DECISION_MADE = "A player whose hand can't be filled plays with fewer tiles."
DECISION: JsonValue = {
    "text": DECISION_TEXT,
    "unclear": DECISION_UNCLEAR,
    "decision": DECISION_MADE,
}

# `make check` fails while BROKEN.md is there.
BREAKABLE_MAKEFILE = (
    "setup:\n\t@true\n\n"
    "check:\n\t@if test -f BROKEN.md; then echo 'BROKEN.md is there'; exit 1; fi\n\n"
    "test:\n\t@true\n"
)


def lists_decision(turn: RoleTurn) -> RoleTurn:
    """The implementer's turn, with DECISION listed under FR-20 in its result."""

    def play(cwd: Path) -> list[RawMessage]:
        messages = turn.play(cwd)
        for message in messages:
            result = message.get("structured_output")
            if isinstance(result, dict):
                result["decisions"] = [DECISION]
        return messages

    return replace(turn, play=play)


def decision_finding(mark: str, problem: str) -> JsonValue:
    return {
        "file": "TILES.md",
        "line": 1,
        "label": "F12",
        "label_reason": "The decision breaks RULE-12.",
        "mark": mark,
        "problem": problem,
        "failure_case": "A game of 4 players.",
    }


def decision_reviewer_turn(findings: list[JsonValue]) -> RoleTurn:
    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each disagreement and decision.",
            "findings": findings,
            "dropped": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(DECISION_REVIEWER, turn)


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


def round_with_findings() -> list[RoleTurn]:
    """The implementer's work, which lists no decision, then a round whose review finds
    an important finding, R1-1, and a nit, R1-2."""
    return [
        implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
        quality_reviewer_turn(
            [finding("important", SKIPS_PLAYER), finding("nit", UNSEEDED)]
        ),
        doc_reviewer_turn(),
    ]


def round_with_nothing_to_answer() -> list[RoleTurn]:
    """The implementer's work, which lists DECISION, then a round with no finding."""
    return [
        lists_decision(implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles")),
        quality_reviewer_turn([]),
        doc_reviewer_turn(),
    ]


def roles_in_order(roles: ScriptedQuery) -> list[str]:
    return [call.role for call in roles.calls]


def test_decision_reviewer_reviews_the_list_once_the_answer_to_the_round_passes(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *round_with_findings(),
            lists_decision(
                implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player")
            ),
            fix_validator_turn({"R1-1": None}),
            decision_reviewer_turn([]),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    order = roles_in_order(roles)
    implementer_calls = [p for p, role in enumerate(order) if role == IMPLEMENTER.name]
    # FR-590-3: after the implementer's answer to the round's findings, which lists
    # the decision.
    assert len(implementer_calls) == 2
    assert order.count(DECISION_REVIEWER) == 1
    assert order.index(DECISION_REVIEWER) > implementer_calls[1]
    [prompt] = roles.prompts_of(DECISION_REVIEWER)
    # FR-590-3: it reviews the decision the implementer's last result lists.
    assert DECISION_TEXT in prompt
    assert DECISION_MADE in prompt
    # FR-603-2, FR-29: no finding to check, so the board shows the PR has nothing for
    # the owner to settle.
    assert board_status(github) == "In review"


def test_decision_reviewer_waits_for_an_answer_that_passes_the_check_step(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": BREAKABLE_MAKEFILE})
    roles = ScriptedQuery(
        [
            *round_with_findings(),
            lists_decision(
                implementer_turn(
                    {"TILES.md": "Dealt tiles\n", "BROKEN.md": "x\n"},
                    "Deal to every player",
                )
            ),
            lists_decision(
                implementer_turn({"BROKEN.md": None}, "Remove the broken file")
            ),
            fix_validator_turn({"R1-1": None}),
            decision_reviewer_turn([]),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    order = roles_in_order(roles)
    implementer_calls = [p for p, role in enumerate(order) if role == IMPLEMENTER.name]
    # FR-590-3: the answer failed the check step, so the decision reviewer started
    # only after the try that passed it.
    assert len(implementer_calls) == 3
    assert order.count(DECISION_REVIEWER) == 1
    assert order.index(DECISION_REVIEWER) > implementer_calls[2]


def test_decision_reviewer_reviews_the_work_when_the_round_gives_nothing_to_answer(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery([*round_with_nothing_to_answer(), decision_reviewer_turn([])])
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    order = roles_in_order(roles)
    # FR-590-3: once the round ends, with no answer from the implementer first.
    assert order.count(DECISION_REVIEWER) == 1
    assert order.index(DECISION_REVIEWER) > order.index(QUALITY_REVIEWER)
    assert order.index(DECISION_REVIEWER) > order.index(DOC_REVIEWER)
    assert order.count(IMPLEMENTER.name) == 1
    [prompt] = roles.prompts_of(DECISION_REVIEWER)
    # FR-590-3: it reviews the decision the implementer's result lists.
    assert DECISION_TEXT in prompt
    assert DECISION_UNCLEAR in prompt
    assert DECISION_MADE in prompt
    # FR-603-2, FR-29: no finding to check, so the board shows the PR has nothing for
    # the owner to settle.
    assert board_status(github) == "In review"


def test_important_decision_finding_goes_back_with_the_answers_not_accepted(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *round_with_findings(),
            lists_decision(
                implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player")
            ),
            fix_validator_turn({"R1-1": STILL_SKIPS}),
            decision_reviewer_turn([decision_finding("important", BREAKS_RULE)]),
            lists_decision(
                implementer_turn({"TILES.md": "Dealt 7 to all\n"}, "Deal 7 to all")
            ),
            fix_validator_turn({"R1-1": None, "R1-3": None}),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    implementer_prompts = roles.prompts_of(IMPLEMENTER.name)
    assert len(implementer_prompts) == 3
    given_back = implementer_prompts[2]
    # FR-590-11: the decision reviewer's important finding, numbered after the
    # round's, in the one answer with the finding whose answer the fix validator
    # didn't accept (FR-440-4).
    assert "R1-3" in given_back
    assert BREAKS_RULE in given_back
    assert "R1-1" in given_back
    assert SKIPS_PLAYER in given_back
    assert STILL_SKIPS in given_back
    first_check, second_check = roles.prompts_of(FIX_VALIDATOR)
    # FR-590-12: the fix validator checks the implementer's answer to the decision
    # reviewer's finding, after that answer.
    assert "R1-3" in second_check
    assert BREAKS_RULE in second_check
    assert BREAKS_RULE not in first_check
    assert roles_in_order(roles)[-2:] == [IMPLEMENTER.name, FIX_VALIDATOR]
    # FR-603-2, FR-29: the fix validator accepted the answer, so no finding to check
    # holds the PR, and the board shows it has nothing for the owner to settle.
    assert board_status(github) == "In review"


def test_decision_finding_whose_answer_is_not_accepted_becomes_a_finding_to_check(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *round_with_nothing_to_answer(),
            decision_reviewer_turn([decision_finding("important", BREAKS_RULE)]),
            lists_decision(
                implementer_turn({"TILES.md": "Dealt 7 tiles\n"}, "Deal 7 tiles")
            ),
            fix_validator_turn({"R1-1": STILL_BREAKS}),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    implementer_prompts = roles.prompts_of(IMPLEMENTER.name)
    # FR-590-11: the implementer gets the decision reviewer's important finding.
    assert len(implementer_prompts) == 2
    assert BREAKS_RULE in implementer_prompts[1]
    [check] = roles.prompts_of(FIX_VALIDATOR)
    # FR-590-12: the fix validator checks the answer to it.
    assert "R1-1" in check
    assert BREAKS_RULE in check
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    [waits] = issue_comments(github)
    # FR-590-12, FR-29: a finding to check holds the PR for the owner.
    assert board_status(github) == "Needs attention"
    # FR-590-12, FR-30, FR-76: listed with the fix validator's reason as what to
    # check.
    assert "R1-1" in comment
    assert STILL_BREAKS in comment
    assert "R1-1" in waits
    assert STILL_BREAKS in waits
