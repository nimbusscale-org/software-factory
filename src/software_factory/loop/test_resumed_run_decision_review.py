"""Tests of how a resumed run carries on the decision reviewer's review, or skips it
once it finished."""

import asyncio
import json
import re
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from software_factory.fake_role_users import fake_role_users
from software_factory.github.fake_github import REPO
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    STARTED,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError, RunRequest, run
from software_factory.roles.decision_reviewer import DECISION_REVIEWER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.github.pull_request import PullRequest
    from software_factory.loop.run import Services
    from software_factory.roles.fake_agent_sdk import RawMessage

JOB_LIST = "jobs.jsonl"
RESUMED = STARTED + timedelta(days=1)
NOTES = "NOTES.md"
BREAKS_RULE = "The decision deals 9 tiles, and RULE-12 says each player gets 7."
DECISION: JsonValue = {
    "text": "Each player gets a hand of tiles.",
    "unclear": "The issue doesn't say what happens when the bag runs out.",
    "decision": "A player whose hand can't be filled plays with fewer tiles.",
}


def run_services(
    github: FakeGitHub, roles: ScriptedQuery, remote: Path, tmp_path: Path
) -> Services:
    """The services of a run, or of a resume of it, which share its copies folder, its
    job list, and its transcripts in the run folder."""
    return replace(
        services(github, roles, remote, tmp_path / "copies"),
        runner=RoleRunner(roles, transcripts=tmp_path / "run" / "transcripts"),
        job_list=tmp_path / JOB_LIST,
        role_users=fake_role_users(tmp_path / "homes"),
    )


def resume(services: Services) -> PullRequest:
    request = RunRequest(
        repo=REPO, issue_number=ISSUE_NUMBER, started_at=RESUMED, resume=True
    )
    return asyncio.run(run(request, services))


def job_lines(tmp_path: Path) -> list[dict[str, str]]:
    return [json.loads(text) for text in (tmp_path / JOB_LIST).read_text().splitlines()]


def listing_decision_work() -> RoleTurn:
    """The implementer's work, with DECISION listed under FR-20 in its result."""
    turn = implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles")

    def play(cwd: Path) -> list[RawMessage]:
        messages = turn.play(cwd)
        for message in messages:
            result = message.get("structured_output")
            if isinstance(result, dict):
                result["decisions"] = [DECISION]
        return messages

    return replace(turn, play=play)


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


def failed(role: str) -> RoleTurn:
    """The role writes notes in its copy, and then its session ends with an error."""

    def play(cwd: Path) -> list[RawMessage]:
        (cwd / NOTES).write_text("Look at the deal\n")
        return [result_message(is_error=True, result="API Error: 500")]

    return RoleTurn(role, play)


IMPORTANT: JsonValue = {
    "file": "TILES.md",
    "line": 1,
    "label": "F12",
    "label_reason": "The decision breaks RULE-12.",
    "mark": "important",
    "problem": BREAKS_RULE,
    "failure_case": "A game of 4 players.",
}


def test_resumed_run_skips_a_decision_review_that_finished(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stopping = ScriptedQuery(
        [
            listing_decision_work(),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            decision_reviewer_turn([IMPORTANT]),
            failed(IMPLEMENTER.name),
        ]
    )
    with pytest.raises(RunEndedError):
        start_run(run_services(github, stopping, remote, tmp_path))
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Hands of 7\n"}, "Deal 7 tiles"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    assert not roles.turns
    # TD-381-6: the decision review's record stands in for running it again.
    assert roles.prompts_of(DECISION_REVIEWER) == []
    [answer] = roles.prompts_of(IMPLEMENTER.name)
    assert "R1-1" in answer
    assert BREAKS_RULE in answer


def test_resumed_run_carries_on_the_decision_reviewer_in_the_copy_it_left(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stopping = ScriptedQuery(
        [
            listing_decision_work(),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            failed(DECISION_REVIEWER),
        ]
    )
    with pytest.raises(RunEndedError):
        start_run(run_services(github, stopping, remote, tmp_path))
    [start] = [
        line
        for line in job_lines(tmp_path)
        if line["line"] == "start" and line["kind"] == "decision_reviewer"
    ]
    copy = tmp_path / "copies" / "round-1-decision-review" / "decision-reviewer"
    # TD-381-2: a path that names its job.
    assert start["copy"] == str(copy)
    project_key = re.sub(r"[^A-Za-z0-9]", "-", start["copy"])
    transcript = tmp_path / "run" / "transcripts" / project_key
    transcript.mkdir(parents=True)
    reply = {"type": "assistant", "message": {"role": "assistant", "content": "On it."}}
    (transcript / f"{start['session_id']}.jsonl").write_text(json.dumps(reply) + "\n")
    seen: list[bool] = []
    done = decision_reviewer_turn([])

    def play(cwd: Path) -> list[RawMessage]:
        seen.append((cwd / NOTES).exists())
        return done.play(cwd)

    roles = ScriptedQuery([replace(done, play=play)])

    resume(run_services(github, roles, remote, tmp_path))

    assert not roles.turns
    [options] = roles.options_of(DECISION_REVIEWER)
    # TD-381-3.
    assert options.resume == start["session_id"]
    # TD-381-2: it carries on in the review copy its stopped run left.
    assert seen == [True]
