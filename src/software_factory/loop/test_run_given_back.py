"""Tests of a run's answers to the findings the fix validator gives back."""

from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    SeenReviewCopies,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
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

DECLINE_REASON = "The issue says a game has at most 4 players."
NOT_ACCEPTED = "The issue allows 5 players, so the decline's reason doesn't hold."
# `make check` fails while BROKEN.md is there.
BREAKABLE_MAKEFILE = (
    "setup:\n\t@true\n\n"
    "check:\n\t@if test -f BROKEN.md; then echo 'BROKEN.md is there'; exit 1; fi\n\n"
    "test:\n\t@true\n"
)


def fix_validator_turn(
    verdicts: Mapping[str, str | None], seen: SeenReviewCopies | None = None
) -> RoleTurn:
    """The fix validator accepts the answer to each finding in `verdicts` whose reason
    is None, and rejects each other one with its reason.

    When `seen` isn't None, it keeps a copy of the validation copy.
    """

    def turn(cwd: Path) -> list[RawMessage]:
        if seen is not None:
            seen.keep(cwd, "fix-validation")
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each answer.",
            "verdicts": [
                {
                    "finding_id": finding_id,
                    "accepted": reason is None,
                    "reason": "It holds." if reason is None else reason,
                }
                for finding_id, reason in verdicts.items()
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FIX_VALIDATOR, turn)


def first_round() -> list[RoleTurn]:
    return [
        implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
        quality_reviewer_turn([finding("important", "The deal skips a player.")]),
        doc_reviewer_turn(),
    ]


def test_finding_fixed_after_its_decline_was_given_back_isnt_declined(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *first_round(),
            implementer_turn(
                {}, "Nothing to commit", declined=[("R1-1", DECLINE_REASON)]
            ),
            fix_validator_turn({"R1-1": NOT_ACCEPTED}),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            fix_validator_turn({"R1-1": None}),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"), rounds=1)

    assert not roles.turns
    given_back = roles.prompts_of(IMPLEMENTER.name)[2]
    # FR-440-4.
    assert NOT_ACCEPTED in given_back
    [opened] = github.pull_requests
    # TD-5: the last answer to R1-1 is a fix, so the description lists no decline.
    assert "R1-1" not in opened.body
    assert DECLINE_REASON not in opened.body


def test_second_check_gets_only_the_changes_of_the_answer_it_checks(
    remote: Path, tmp_path: Path
) -> None:
    seen = SeenReviewCopies(tmp_path / "seen")
    roles = ScriptedQuery(
        [
            *first_round(),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            fix_validator_turn({"R1-1": "It still skips a player."}, seen),
            implementer_turn({"RULES.md": "Rules\n"}, "Deal in turn order"),
            fix_validator_turn({"R1-1": None}, seen),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"), rounds=1)

    assert not roles.turns
    # TR-439-1: each check gets the changes of the answer it checks.
    assert [
        run_git("diff", "HEAD", "--name-only", cwd=copy).splitlines()
        for copy in seen.copies
    ] == [["TILES.md"], ["RULES.md"]]


def test_answer_to_findings_given_back_gets_check_step_tries(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": BREAKABLE_MAKEFILE})
    roles = ScriptedQuery(
        [
            *first_round(),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            fix_validator_turn({"R1-1": "It still skips a player."}),
            implementer_turn(
                {"TILES.md": "Dealt to all\n", "BROKEN.md": "x\n"}, "Deal to all"
            ),
            implementer_turn({"BROKEN.md": None}, "Remove the broken file"),
            fix_validator_turn({"R1-1": None}),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"), rounds=1)

    assert not roles.turns
    implementer_prompts = roles.prompts_of(IMPLEMENTER.name)
    # FR-163: the answer to the findings given back failed the check step, so the
    # implementer got a try.
    assert len(implementer_prompts) == 4
    assert "BROKEN.md is there" in implementer_prompts[3]
    # FR-440-5: the second check comes after the try that passed the check step.
    assert [call.role for call in roles.calls][-2:] == [IMPLEMENTER.name, FIX_VALIDATOR]
