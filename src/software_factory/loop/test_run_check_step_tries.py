"""Tests of how many tries a run gives the implementer when the check step fails."""

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import query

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
from software_factory.loop.run import RunEndedError
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import (
    ReplayTransport,
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Mapping
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

# `make check` fails while BROKEN.md is there.
MAKEFILE = (
    "setup:\n\t@true\n\n"
    "check:\n\t@if test -f BROKEN.md; then echo 'BROKEN.md is there'; exit 1; fi\n\n"
    "test:\n\t@true\n"
)
CHECK_FAILED = "BROKEN.md is there"

TRIES = 4
TILES = "def deal(players):\n    # The board draws them first.\n    return players\n"
FLAG_WORDS = "BREAKS-MARK The board draws them first."
PROBLEM = "The deal skips the last player."
NOT_ACCEPTED = "The fix still skips a player."


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE})
    return author


def flagging_each_comment(
    *, prompt: str, options: ClaudeAgentOptions
) -> AsyncIterator[Message]:
    answer: JsonValue = {
        "rest_of_system": {"breaks": True, "words": FLAG_WORDS},
        "spec_items": {"breaks": False, "words": ""},
    }
    transport = ReplayTransport([result_message(structured_output=answer)])
    return query(prompt=prompt, options=options, transport=transport)


def rejecting_fix_validator_turn(finding_id: str) -> RoleTurn:
    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked the answer.",
            "verdicts": [
                {"finding_id": finding_id, "accepted": False, "reason": NOT_ACCEPTED}
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FIX_VALIDATOR, turn)


def failing_until_the_last_try(files: Mapping[str, str], name: str) -> list[RoleTurn]:
    """The implementer's result, which writes `files`, and its tries. Only the last try
    passes the check step."""
    return [
        implementer_turn({**files, "BROKEN.md": "x\n"}, f"Do the {name}"),
        *(
            implementer_turn({"BROKEN.md": f"{number}\n"}, f"Try {number}: {name}")
            for number in range(1, TRIES)
        ),
        implementer_turn({"BROKEN.md": None}, f"Remove the broken file: {name}"),
    ]


def test_each_of_the_implementers_results_gets_four_tries(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *failing_until_the_last_try({"tiles.py": TILES}, "work"),
            *failing_until_the_last_try({"FLAGS.md": "Flags\n"}, "flag answer"),
            quality_reviewer_turn([finding("important", PROBLEM)]),
            doc_reviewer_turn(),
            *failing_until_the_last_try({"ROUND.md": "Round\n"}, "round answer"),
            rejecting_fix_validator_turn("R1-1"),
            *failing_until_the_last_try({"BACK.md": "Back\n"}, "second answer"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )
    github = fake_github()
    run_services = replace(
        services(github, roles, remote, tmp_path / "home"),
        comment_check_query=flagging_each_comment,
    )

    start_run(run_services)

    assert not roles.turns
    prompts = roles.prompts_of(IMPLEMENTER.name)
    a_result_and_its_tries = [False] + [True] * TRIES
    # FR-794-1: the work, the answer to the comment check, the answer to the round and
    # the answer to the finding given back each get 4 tries of their own.
    assert [CHECK_FAILED in prompt for prompt in prompts] == a_result_and_its_tries * 4
    [_, flags_prompt, round_prompt, given_back_prompt] = prompts[:: TRIES + 1]
    assert "BREAKS-MARK" in flags_prompt
    assert PROBLEM in round_prompt
    assert NOT_ACCEPTED in given_back_prompt
    # FR-794-1: a try gets none of a round's findings.
    tries = [prompt for prompt in prompts if CHECK_FAILED in prompt]
    assert not [prompt for prompt in tries if PROBLEM in prompt]
    # FR-794-1: a try is outside the run's rounds, so no review follows it.
    assert len(roles.prompts_of(QUALITY_REVIEWER)) == 1
    assert len(roles.prompts_of(DOC_REVIEWER)) == 1
    assert len(github.pull_requests) == 1


def test_run_ends_when_the_fourth_try_still_fails_the_check_step(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"BROKEN.md": "x\n"}, "Add the tiles"),
            *(
                implementer_turn({"BROKEN.md": f"{number}\n"}, f"Try {number}")
                for number in range(1, TRIES + 1)
            ),
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError):
        start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-794-1, FR-164: the first result and 4 tries, and no review.
    assert [call.role for call in roles.calls] == [IMPLEMENTER.name] * (TRIES + 1)
    # FR-164: the run ends without a PR, and the issue's comment gives what failed,
    # with its output.
    assert not github.pull_requests
    assert board_status(github) == "Needs attention"
    [comment] = issue_comments(github)
    assert "make check" in comment
    assert CHECK_FAILED in comment
