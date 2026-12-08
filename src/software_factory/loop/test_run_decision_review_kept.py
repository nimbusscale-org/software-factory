"""Tests of what a run tells the decision reviewer, and of what it keeps and posts from
the decision reviewer's review."""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    MAKEFILE_WITH_TEST,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.decision_reviewer import DECISION_REVIEWER
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

TEST_FILE = "tests/needs_tiles.sh"
SKIPS_PLAYER = "The deal skips the last player."
UNSEEDED = "The shuffle isn't seeded."
OLD_RULE = "RULE-3 and the code disagree on the hand size, as they did before the work."
OPEN_FACT = "The owner's comment on issue #3 may settle another hand size."
EVIDENCE = "The issue tool read #3. Its last comment says each player gets 7 tiles."
DECISION: JsonValue = {
    "text": "Each player gets a hand of tiles.",
    "unclear": "The issue doesn't say what happens when the bag runs out.",
    "decision": "A player whose hand can't be filled plays with fewer tiles.",
}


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


def decision_finding(label: str, mark: str, problem: str) -> JsonValue:
    return {
        "file": "TILES.md",
        "line": 1,
        "label": label,
        "label_reason": "The decision and the rule disagree.",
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


def important_fact(finding_id: str) -> RoleTurn:
    """The fact checker marks the finding with `finding_id` important."""

    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each finding.",
            "settled": [
                {
                    "finding_id": finding_id,
                    "label": "F12",
                    "label_reason": "The owner's comment settles the hand size.",
                    "mark": "important",
                    "evidence": EVIDENCE,
                }
            ],
            "still_open": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FACT_CHECKER, turn)


def test_decision_reviewer_in_a_run_is_told_the_checks_passed(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_acceptance_branch(author, {TEST_FILE: "test -f TILES.md\n"})
    roles = ScriptedQuery(
        [
            lists_decision(implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles")),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            decision_reviewer_turn([]),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    assert not roles.turns
    [prompt] = roles.prompts_of(DECISION_REVIEWER)
    # TR-590-1: what TR-21 gives the doc reviewer, which includes that `make check`,
    # the acceptance test files and the doc check passed on the work.
    assert "make check" in prompt
    assert "doc check" in prompt.lower()
    assert "passed" in prompt
    assert TEST_FILE in prompt


def test_decision_reviewers_finding_to_check_goes_to_the_fact_checker(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            lists_decision(implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles")),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            decision_reviewer_turn([decision_finding("V1", "to_check", OPEN_FACT)]),
            important_fact("R1-1"),
            implementer_turn({"TILES.md": "Hands of 7\n"}, "Deal 7 tiles"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    assert not roles.turns
    [check] = roles.prompts_of(FACT_CHECKER)
    order = [call.role for call in roles.calls]
    answer = [p for p, role in enumerate(order) if role == IMPLEMENTER.name][1]
    # FR-601-1: after the decision reviewer's review, before the implementer gets its
    # finding.
    assert "R1-1" in check
    assert OPEN_FACT in check
    assert order.index(DECISION_REVIEWER) < order.index(FACT_CHECKER) < answer
    [_, given] = roles.prompts_of(IMPLEMENTER.name)
    # FR-113, FR-590-11: the fact checker marked it important, so the implementer gets
    # it.
    assert "### R1-1, an important finding" in given
    # FR-114.
    assert EVIDENCE in given
    [validated] = roles.prompts_of(FIX_VALIDATOR)
    # FR-590-12.
    assert "R1-1" in validated


def test_run_keeps_and_posts_the_decision_reviewers_findings(
    remote: Path, tmp_path: Path
) -> None:
    review_list = tmp_path / "reviews.jsonl"
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn(
                [finding("important", SKIPS_PLAYER), finding("nit", UNSEEDED)]
            ),
            doc_reviewer_turn(),
            lists_decision(
                implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player")
            ),
            accepting_fix_validator_turn(["R1-1"]),
            decision_reviewer_turn([decision_finding("F12", "pre_existing", OLD_RULE)]),
        ]
    )
    github = fake_github()

    start_run(
        replace(
            services(github, roles, remote, tmp_path / "home"), review_list=review_list
        )
    )

    assert not roles.turns
    entries = [json.loads(line) for line in review_list.read_text().splitlines()]
    [entry] = [e for e in entries if e.get("reviewer") == DECISION_REVIEWER]
    # FR-63, TD-601-1: what the decision reviewer handed back, with the ID of its
    # finding, numbered after the round's.
    assert entry["result"]["findings"][0]["problem"] == OLD_RULE
    assert entry["finding_ids"] == {"R1-3": "/findings/0"}
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-90.
    assert "the quality reviewer, the doc reviewer and the decision reviewer" in comment
    # FR-25, FR-62: the pre-existing finding the implementer didn't get, with the
    # reviewer it came from.
    assert "R1-3" in comment
    assert OLD_RULE in comment
    assert "from the decision reviewer" in comment


def test_pr_comment_names_only_the_reviewers_that_reviewed_the_work(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-90: the implementer listed no decision, so the decision reviewer didn't
    # review the work.
    assert "the quality reviewer and the doc reviewer" in comment
    assert DECISION_REVIEWER not in comment
