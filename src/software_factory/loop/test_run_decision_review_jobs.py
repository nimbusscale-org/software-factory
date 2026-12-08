"""Tests of the decision reviewer's job in a run: its copy, its record in the run
folder, the fact checker's check of its findings, the PR's comment, and a resumed
run."""

import asyncio
import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.github.fake_github import REPO
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    STARTED,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    open_fact_check_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError, RunRequest, run
from software_factory.roles.decision_reviewer import DECISION_REVIEWER
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.loop.run import Services
    from software_factory.roles.fake_agent_sdk import RawMessage

BREAKS_RULE = "The decision deals 9 tiles, and RULE-12 says each player gets 7."
MAY_BREAK = "The decision may break a rule the parent issue's comments settle."
WHAT_TO_CHECK = "Whether the parent issue's comments settle the hand size."
DECISION: JsonValue = {
    "text": "Each player gets a hand of tiles.",
    "unclear": "The issue doesn't say what happens when the bag runs out.",
    "decision": "A player whose hand can't be filled plays with fewer tiles.",
}


def listing_decision(files: dict[str, str | None], message: str) -> RoleTurn:
    """The implementer's turn, with DECISION listed under FR-20 in its result."""
    turn = implementer_turn(files, message)

    def play(cwd: Path) -> list[RawMessage]:
        messages = turn.play(cwd)
        for each in messages:
            result = each.get("structured_output")
            if isinstance(result, dict):
                result["decisions"] = [DECISION]
        return messages

    return replace(turn, play=play)


def decision_finding(label: str, mark: str, problem: str) -> JsonValue:
    return {
        "file": "TILES.md",
        "line": 1,
        "label": label,
        "label_reason": "The decision breaks RULE-12.",
        "mark": mark,
        "problem": problem,
        "failure_case": "A game of 4 players.",
    }


def decision_reviewer_turn(findings: list[JsonValue]) -> RoleTurn:
    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each decision.",
            "findings": findings,
            "dropped": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(DECISION_REVIEWER, turn)


def accepting(finding_id: str) -> RoleTurn:
    result: JsonValue = {
        "status": "done",
        "reason": "Checked each answer.",
        "verdicts": [
            {"finding_id": finding_id, "accepted": True, "reason": "It deals 7."}
        ],
    }
    return RoleTurn(FIX_VALIDATOR, lambda _: [result_message(structured_output=result)])


def failed_implementer() -> RoleTurn:
    """The implementer's session ends with an error, so its job aborts."""
    return RoleTurn(
        IMPLEMENTER.name,
        lambda _: [result_message(is_error=True, result="API Error: 500")],
    )


def round_with_nothing_to_answer() -> list[RoleTurn]:
    """The implementer's work, which lists DECISION, then a round with no finding."""
    return [
        listing_decision({"TILES.md": "Tiles\n"}, "Add the tiles"),
        quality_reviewer_turn([]),
        doc_reviewer_turn(),
    ]


def run_services(
    github: FakeGitHub, roles: ScriptedQuery, remote: Path, tmp_path: Path
) -> Services:
    """The services of a run, or of a resume of it, which share its copies folder, its
    job list and its review list."""
    return replace(
        services(github, roles, remote, tmp_path / "copies"),
        job_list=tmp_path / "jobs.jsonl",
        review_list=tmp_path / "reviews.jsonl",
    )


def resume(services: Services) -> None:
    request = RunRequest(
        repo=REPO,
        issue_number=ISSUE_NUMBER,
        started_at=STARTED + timedelta(days=1),
        resume=True,
    )
    asyncio.run(run(request, services))


def pr_comment(github: FakeGitHub) -> str:
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    return comment


def test_pr_comment_names_the_decision_reviewer_when_it_started(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery([*round_with_nothing_to_answer(), decision_reviewer_turn([])])
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "copies"))

    # FR-90.
    assert DECISION_REVIEWER in pr_comment(github)


def test_decision_reviewer_works_in_a_copy_whose_path_names_its_job(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery([*round_with_nothing_to_answer(), decision_reviewer_turn([])])

    start_run(services(fake_github(), roles, remote, tmp_path / "copies"))

    [options] = roles.options_of(DECISION_REVIEWER)
    # TD-381-2: a path named for the decision reviewer's job.
    assert options.cwd is not None
    assert Path(options.cwd) == tmp_path / "copies" / "decision-review" / (
        "decision-reviewer"
    )


def test_fact_checker_checks_the_decision_reviewers_finding_to_check(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *round_with_nothing_to_answer(),
            decision_reviewer_turn([decision_finding("V1", "to_check", MAY_BREAK)]),
            open_fact_check_turn("R1-1", WHAT_TO_CHECK),
        ]
    )
    github = fake_github()

    start_run(run_services(github, roles, remote, tmp_path))

    assert not roles.turns
    [check] = roles.prompts_of(FACT_CHECKER)
    # FR-601-1, TD-601-1: the round had no finding, so the decision reviewer's first
    # finding is R1-1.
    assert "R1-1" in check
    assert MAY_BREAK in check
    # FR-30: the fact checker left it open, so the PR's comment lists it to check.
    assert MAY_BREAK in pr_comment(github)
    entries = [
        json.loads(line)
        for line in (tmp_path / "reviews.jsonl").read_text().splitlines()
    ]
    [review] = [e for e in entries if e.get("reviewer") == DECISION_REVIEWER]
    [fact_check] = [e for e in entries if e.get("checker") == FACT_CHECKER]
    # FR-63: what the decision reviewer handed back, with its finding's ID, and the
    # fact checker's check, with the reviewer the finding came from.
    assert review["finding_ids"] == {"R1-1": "/findings/0"}
    assert review["result"]["findings"][0]["problem"] == MAY_BREAK
    assert fact_check["reviewers"] == {"R1-1": DECISION_REVIEWER}


def test_resumed_run_keeps_a_decision_review_that_finished(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stopped = ScriptedQuery(
        [
            *round_with_nothing_to_answer(),
            decision_reviewer_turn([decision_finding("F12", "important", BREAKS_RULE)]),
            failed_implementer(),
        ]
    )
    with pytest.raises(RunEndedError):
        start_run(run_services(github, stopped, remote, tmp_path))
    roles = ScriptedQuery(
        [
            listing_decision({"TILES.md": "Dealt 7 tiles\n"}, "Deal 7 tiles"),
            accepting("R1-1"),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # FR-381-2, TD-381-6: the decision review finished, so the resumed run keeps what
    # it handed back, and doesn't start the decision reviewer again.
    assert [call.role for call in roles.calls] == [IMPLEMENTER.name, FIX_VALIDATOR]
    [check] = roles.prompts_of(FIX_VALIDATOR)
    assert "R1-1" in check
    assert BREAKS_RULE in check
