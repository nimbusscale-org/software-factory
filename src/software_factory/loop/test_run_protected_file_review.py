"""Tests of a run's review, by the decision reviewer, of each protected file the run's
work changes, against the run's issue."""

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

# A project with a protected file and a protected folder.
PROJECT = {
    "software-factory.toml": '[protected_files]\npaths = ["ruff.toml", "lint/"]\n',
    "ruff.toml": "line-length = 88\n",
    "lint/rules.toml": "select = []\n",
}
RUFF_REASON = "The tiles module needs longer lines for its tables."
LATER_RUFF_REASON = "The tile tables, which the answer made wider, need longer lines."
RULES_REASON = "The issue asks for the tile rules to be linted."
SKIPS_PLAYER = "The deal skips the last player."
NOT_NEEDED = "The issue asks for tiles, and nothing in it needs longer lines."
STILL_NOT_NEEDED = "The answer still sets the line length to 100."
ACCEPTED = "The fix handles every case the finding covers."

DECISION_TEXT = "Each player gets a hand of tiles."
DECISION_MADE = "A player whose hand can't be filled plays with fewer tiles."
DECISION: JsonValue = {
    "text": DECISION_TEXT,
    "unclear": "The issue doesn't say what happens when the bag runs out.",
    "decision": DECISION_MADE,
}


def gives(
    turn: RoleTurn,
    reasons: Mapping[str, str],
    decisions: list[JsonValue] | None = None,
) -> RoleTurn:
    """The implementer's turn, with a reason for each protected file in `reasons` in
    its result, and `decisions` listed under FR-20."""

    def play(cwd: Path) -> list[RawMessage]:
        messages = turn.play(cwd)
        for message in messages:
            result = message.get("structured_output")
            if isinstance(result, dict):
                listed: list[JsonValue] = [
                    {"file": file, "reason": reason} for file, reason in reasons.items()
                ]
                result["protected_files"] = listed
                result["decisions"] = list(decisions or [])
        return messages

    return replace(turn, play=play)


def decision_reviewer_turn(findings: list[JsonValue]) -> RoleTurn:
    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each change to a protected file.",
            "findings": findings,
            "dropped": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(DECISION_REVIEWER, turn)


def protected_file_finding(problem: str) -> JsonValue:
    return {
        "file": "ruff.toml",
        "line": 1,
        "label": "F1",
        "label_reason": "The issue's work doesn't need the change.",
        "mark": "important",
        "problem": problem,
        "failure_case": "A line of 100 characters passes the linter.",
    }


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


def roles_in_order(roles: ScriptedQuery) -> list[str]:
    return [call.role for call in roles.calls]


def test_decision_reviewer_reviews_each_protected_file_the_work_changes(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    roles = ScriptedQuery(
        [
            gives(
                implementer_turn(
                    {
                        "TILES.md": "Tiles\n",
                        "ruff.toml": "line-length = 100\n",
                        "lint/rules.toml": 'select = ["E"]\n',
                    },
                    "Add the tiles",
                ),
                {"ruff.toml": RUFF_REASON, "lint/rules.toml": RULES_REASON},
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            decision_reviewer_turn([]),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    order = roles_in_order(roles)
    # FR-648-1, FR-590-3: the work lists no disagreement or decision, and changes
    # protected files, so the decision reviewer reviews it once the round ends.
    assert order.count(DECISION_REVIEWER) == 1
    assert order.index(DECISION_REVIEWER) > order.index(QUALITY_REVIEWER)
    assert order.index(DECISION_REVIEWER) > order.index(DOC_REVIEWER)
    [prompt] = roles.prompts_of(DECISION_REVIEWER)
    # FR-648-1: it gets each protected file the work changes, with the implementer's
    # reason for the change.
    assert "ruff.toml" in prompt
    assert RUFF_REASON in prompt
    assert "lint/rules.toml" in prompt
    assert RULES_REASON in prompt
    # FR-603-2, FR-29: no finding to check, so the board shows the PR has nothing for
    # the owner to settle.
    assert board_status(github) == "In review"


def test_decision_reviewer_reviews_protected_files_after_the_answer_to_the_round(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    roles = ScriptedQuery(
        [
            gives(
                implementer_turn(
                    {"TILES.md": "Tiles\n", "ruff.toml": "line-length = 100\n"},
                    "Add the tiles",
                ),
                {"ruff.toml": RUFF_REASON},
            ),
            quality_reviewer_turn([finding("important", SKIPS_PLAYER)]),
            doc_reviewer_turn(),
            gives(
                implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
                {"ruff.toml": LATER_RUFF_REASON},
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
    # FR-648-1, FR-590-3: after the implementer's answer to the round's findings,
    # which passed the check step.
    assert len(implementer_calls) == 2
    assert order.count(DECISION_REVIEWER) == 1
    assert order.index(DECISION_REVIEWER) > implementer_calls[1]
    [prompt] = roles.prompts_of(DECISION_REVIEWER)
    # FR-648-1: the answer didn't change the protected file again, but the work
    # still changes it, with the reason the implementer's last result gives.
    assert "ruff.toml" in prompt
    assert LATER_RUFF_REASON in prompt


def test_protected_file_is_reviewed_with_the_listed_decisions(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    roles = ScriptedQuery(
        [
            gives(
                implementer_turn(
                    {"TILES.md": "Tiles\n", "ruff.toml": "line-length = 100\n"},
                    "Add the tiles",
                ),
                {"ruff.toml": RUFF_REASON},
                [DECISION],
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            decision_reviewer_turn([]),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-648-1, FR-590-3: one review covers the decision and the protected file.
    [prompt] = roles.prompts_of(DECISION_REVIEWER)
    assert DECISION_TEXT in prompt
    assert DECISION_MADE in prompt
    assert "ruff.toml" in prompt
    assert RUFF_REASON in prompt


def test_unneeded_protected_file_change_left_unfixed_waits_for_the_owner(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    roles = ScriptedQuery(
        [
            gives(
                implementer_turn(
                    {"TILES.md": "Tiles\n", "ruff.toml": "line-length = 100\n"},
                    "Add the tiles",
                ),
                {"ruff.toml": RUFF_REASON},
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            decision_reviewer_turn([protected_file_finding(NOT_NEEDED)]),
            gives(
                implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal the tiles"),
                {"ruff.toml": RUFF_REASON},
            ),
            fix_validator_turn({"R1-1": STILL_NOT_NEEDED}),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    implementer_prompts = roles.prompts_of(IMPLEMENTER.name)
    # FR-648-1, FR-590-11: the decision reviewer's important finding on the change
    # goes back to the implementer.
    assert len(implementer_prompts) == 2
    assert NOT_NEEDED in implementer_prompts[1]
    # FR-590-12: the fix validator didn't accept the answer, so the finding is one to
    # check, which holds the PR for the owner (FR-29).
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    [waits] = issue_comments(github)
    assert board_status(github) == "Needs attention"
    # FR-590-12, FR-30, FR-76: listed with the fix validator's reason as what to
    # check.
    assert "R1-1" in comment
    assert STILL_NOT_NEEDED in comment
    assert "R1-1" in waits
    assert STILL_NOT_NEEDED in waits
