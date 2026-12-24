"""Tests that a run has the comment check check the implementer's comments before its
round, and gives the implementer what the comment check flagged, once."""

import json
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import query

from software_factory.loop.conftest import (
    SeenReviewCopies,
    board_status,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    issue_comments,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import (
    ReplayTransport,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Mapping
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.loop.run import Services

# `make check` fails while BROKEN.md is there. Each test file is a Python script that
# the project's `test` target runs.
MAKEFILE = (
    "setup:\n\t@true\n\n"
    "check:\n\t@if test -f BROKEN.md; then echo 'BROKEN.md is there'; exit 1; fi\n\n"
    "test:\n\t@python3 '$(FILE)'\n"
)
CHECK_FAILED = "BROKEN.md is there"

TILES_FILE = "tiles.py"
# Each comment carries a mark, which the fake comment check looks for in its call.
TILES = """\
def deal(players):
    # Deals 7 tiles to each player. The board draws them first. FLAG-MARK
    return {player: 7 for player in players}


def count(tiles):
    # Counts each tile once. KEEP-MARK
    return len(tiles)


def size(tiles):
    return len(tiles)  # One for each tile. LINE-END-MARK
"""
FLAG_LINE = 2
# The implementer's answer to what the comment check flagged.
ANSWERED = TILES.replace("The board draws them first. FLAG-MARK", "ANSWERED-MARK")
# What the fake comment check says breaks the rule, for each comment it flags.
FLAG_WORDS = "BREAKS-MARK The board draws them first."

FLAGGED_LIST = "flagged-comments.jsonl"


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE})
    return author


@dataclass
class FakeCommentCheck:
    """Answers each call of the comment check. It flags a comment when a mark in
    `flagged` is in the call, with that mark's words as what breaks the rule. Keeps
    each call's text."""

    flagged: Mapping[str, str] = field(default_factory=dict)
    # An answer to give every call in place of the above, such as one that doesn't
    # fit the answer's schema.
    answer: JsonValue = None
    texts: list[str] = field(default_factory=list)

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        self.texts.append(prompt)
        words = next((w for mark, w in self.flagged.items() if mark in prompt), None)
        answer: JsonValue = self.answer or {
            "rest_of_system": {"breaks": words is not None, "words": words or ""},
            "spec_items": {"breaks": False, "words": ""},
        }
        message = result_message(structured_output=answer, total_cost_usd=0.01)
        return query(
            prompt=prompt, options=options, transport=ReplayTransport([message])
        )

    def checked(self, mark: str) -> bool:
        return any(mark in text for text in self.texts)


def run_services(
    github: FakeGitHub,
    roles: ScriptedQuery,
    remote: Path,
    tmp_path: Path,
) -> Services:
    """The run's services, with no comment check yet."""
    return replace(
        services(github, roles, remote, tmp_path / "home"),
        flagged_comments=tmp_path / FLAGGED_LIST,
    )


def with_check(run: Services, comment_check: FakeCommentCheck) -> Services:
    return replace(run, comment_check_query=comment_check)


def roles_in_order(roles: ScriptedQuery) -> list[str]:
    return [call.role for call in roles.calls]


def flagged_entries(tmp_path: Path) -> list[JsonValue]:
    flagged_list = tmp_path / FLAGGED_LIST
    if not flagged_list.exists():
        return []
    return [json.loads(line) for line in flagged_list.read_text().splitlines()]


def test_run_gives_the_implementer_what_the_comment_check_flagged_before_its_round(
    remote: Path, tmp_path: Path
) -> None:
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [
            implementer_turn({TILES_FILE: TILES}, "Deal the tiles"),
            implementer_turn({TILES_FILE: ANSWERED}, "Say only what the deal does"),
            quality_reviewer_turn([], seen),
            doc_reviewer_turn(),
        ]
    )
    comment_check = FakeCommentCheck({"FLAG-MARK": FLAG_WORDS})
    github = fake_github()
    run = run_services(github, roles, remote, tmp_path)

    start_run(with_check(run, comment_check))

    assert not roles.turns
    # FR-444-1: it checks each comment the implementer added, other than a comment at
    # the end of a line of code.
    assert comment_check.checked("FLAG-MARK")
    assert comment_check.checked("KEEP-MARK")
    assert not comment_check.checked("LINE-END-MARK")
    [_, flags_prompt] = roles.prompts_of(IMPLEMENTER.name)
    # FR-444-4: the implementer gets the comment the comment check flagged, where it
    # is, and what breaks the rule, and not the comment it didn't flag.
    assert TILES_FILE in flags_prompt
    assert "Deals 7 tiles to each player." in flags_prompt
    assert "BREAKS-MARK" in flags_prompt
    assert "KEEP-MARK" not in flags_prompt
    # TD-3: the implementer gets them in its own session.
    assert roles.options_of(IMPLEMENTER.name)[1].resume is not None
    # FR-444-6: the round starts after the implementer's answer, and reviews it.
    assert roles_in_order(roles)[:2] == [IMPLEMENTER.name, IMPLEMENTER.name]
    assert {QUALITY_REVIEWER, DOC_REVIEWER} <= set(roles_in_order(roles)[2:])
    [review_copy] = seen.copies
    assert (review_copy / TILES_FILE).read_text() == ANSWERED
    assert len(github.pull_requests) == 1
    # FR-444-7.
    [entry] = flagged_entries(tmp_path)
    assert isinstance(entry, dict)
    assert entry["path"] == TILES_FILE
    assert entry["start"] == entry["end"] == FLAG_LINE
    assert "FLAG-MARK" in str(entry["text"])
    assert "BREAKS-MARK" in str(entry["breaks"])


def test_run_starts_its_round_when_the_comment_check_flags_no_comment(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({TILES_FILE: TILES}, "Deal the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    comment_check = FakeCommentCheck()
    github = fake_github()
    run = run_services(github, roles, remote, tmp_path)

    start_run(with_check(run, comment_check))

    assert not roles.turns
    # FR-444-1.
    assert comment_check.checked("FLAG-MARK")
    # FR-444-6: the implementer gets nothing before the round.
    assert roles_in_order(roles)[0] == IMPLEMENTER.name
    assert IMPLEMENTER.name not in roles_in_order(roles)[1:]
    assert len(github.pull_requests) == 1
    # FR-444-7.
    assert flagged_entries(tmp_path) == []


def test_comment_check_checks_only_the_implementers_work_on_the_issue(
    remote: Path, tmp_path: Path
) -> None:
    again = "\n\ndef shuffle(tiles):\n    # Shuffles them. AGAIN-MARK\n    return 1\n"
    fixed = "\n\ndef draw(tiles):\n    # Draws a tile. FIX-MARK\n    return 2\n"
    roles = ScriptedQuery(
        [
            implementer_turn({TILES_FILE: TILES}, "Deal the tiles"),
            implementer_turn({TILES_FILE: ANSWERED + again}, "Answer the flags"),
            quality_reviewer_turn([finding("important", "The deal skips a player.")]),
            doc_reviewer_turn(),
            implementer_turn({TILES_FILE: ANSWERED + again + fixed}, "Deal to all"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )
    comment_check = FakeCommentCheck(
        {"FLAG-MARK": FLAG_WORDS, "AGAIN-MARK": FLAG_WORDS, "FIX-MARK": FLAG_WORDS}
    )
    github = fake_github()
    run = run_services(github, roles, remote, tmp_path)

    start_run(with_check(run, comment_check))

    assert not roles.turns
    # FR-444-1: the comment check checks the implementer's work on the issue, and not
    # its answer to what the comment check flagged, nor its answer to a finding.
    assert comment_check.checked("FLAG-MARK")
    assert not comment_check.checked("AGAIN-MARK")
    assert not comment_check.checked("FIX-MARK")
    # FR-444-4: the implementer gets what the comment check flagged once.
    prompts = roles.prompts_of(IMPLEMENTER.name)
    assert [("BREAKS-MARK" in prompt) for prompt in prompts] == [False, True, False]
    assert len(github.pull_requests) == 1


def test_comment_check_checks_the_try_that_passes_the_check_step(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({TILES_FILE: TILES, "BROKEN.md": "x\n"}, "Deal the tiles"),
            implementer_turn({"BROKEN.md": None}, "Remove the broken file"),
            implementer_turn({TILES_FILE: ANSWERED}, "Say only what the deal does"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    comment_check = FakeCommentCheck({"FLAG-MARK": FLAG_WORDS})
    github = fake_github()
    run = run_services(github, roles, remote, tmp_path)

    start_run(with_check(run, comment_check))

    assert not roles.turns
    [_, retry_prompt, flags_prompt] = roles.prompts_of(IMPLEMENTER.name)
    # FR-794-1: the result that fails the check step goes back to the implementer
    # before the comment check gives it anything.
    assert CHECK_FAILED in retry_prompt
    assert "BREAKS-MARK" not in retry_prompt
    # FR-444-1, FR-444-4: the try that passes the check step gets the comment check.
    assert "BREAKS-MARK" in flags_prompt
    assert len(github.pull_requests) == 1


def test_answer_to_the_comment_check_goes_through_the_check_step_before_the_round(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({TILES_FILE: TILES}, "Deal the tiles"),
            implementer_turn(
                {TILES_FILE: ANSWERED, "BROKEN.md": "x\n"},
                "Say only what the deal does",
            ),
            implementer_turn({"BROKEN.md": None}, "Remove the broken file"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    comment_check = FakeCommentCheck({"FLAG-MARK": FLAG_WORDS})
    github = fake_github()
    run = run_services(github, roles, remote, tmp_path)

    start_run(with_check(run, comment_check))

    assert not roles.turns
    [_, flags_prompt, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert "BREAKS-MARK" in flags_prompt
    # FR-444-6, FR-794-1: the answer failed the check step, so it went back to the
    # implementer before the round started.
    assert CHECK_FAILED in retry_prompt
    assert roles_in_order(roles)[:3] == [IMPLEMENTER.name] * 3
    assert len(github.pull_requests) == 1


def test_comment_check_leaves_out_the_acceptance_test_files(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(
        author,
        {
            "check_tiles.py": (
                "# Checks that the tiles are there. ACCEPT-MARK\n"
                "import pathlib\nimport sys\n\n"
                f"sys.exit(0 if pathlib.Path('{TILES_FILE}').exists() else 1)\n"
            )
        },
    )
    roles = ScriptedQuery(
        [
            implementer_turn({TILES_FILE: TILES}, "Deal the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    comment_check = FakeCommentCheck()
    github = fake_github()
    run = run_services(github, roles, remote, tmp_path)

    start_run(with_check(run, comment_check))

    assert not roles.turns
    # FR-444-1: an acceptance test file isn't the implementer's work.
    assert comment_check.checked("KEEP-MARK")
    assert not comment_check.checked("ACCEPT-MARK")
    assert len(github.pull_requests) == 1


def test_run_ends_when_a_call_of_the_comment_check_fails(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({TILES_FILE: TILES}, "Deal the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    comment_check = FakeCommentCheck(answer={"verdict": "The comment is fine."})
    github = fake_github()
    run = run_services(github, roles, remote, tmp_path)

    with pytest.raises(RunEndedError):
        start_run(with_check(run, comment_check))

    # FR-80: a call that fails aborts the comment check's job, which ends the run
    # before its round.
    assert roles_in_order(roles) == [IMPLEMENTER.name]
    assert github.pull_requests == []
    assert board_status(github) == "Needs attention"
    [comment] = issue_comments(github)
    assert "comment check" in comment
