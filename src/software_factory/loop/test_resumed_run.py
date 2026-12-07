"""Tests of a resumed run that carries on from its job list, after a run that stopped
during its round."""

import asyncio
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.github.fake_github import REPO
from software_factory.loop.conftest import (
    IMPLEMENTER_SESSION,
    ISSUE_NUMBER,
    RUN_BRANCH,
    STARTED,
    board_status,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError, RunRequest, run
from software_factory.roles.fake_agent_sdk import (
    AT_ONCE,
    RoleTurn,
    ScriptedQuery,
    Timing,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.github.pull_request import PullRequest
    from software_factory.loop.run import Services
    from software_factory.roles.fake_agent_sdk import RawMessage

JOB_LIST = "jobs.jsonl"
# A resume starts later than the run it carries on, so a run branch named from the
# resume's start would differ from the run's own.
RESUMED = STARTED + timedelta(days=1)


def run_services(
    github: FakeGitHub, roles: ScriptedQuery, remote: Path, tmp_path: Path
) -> Services:
    """The services of a run, or of a resume of it, which share its copies folder and
    its job list."""
    return replace(
        services(github, roles, remote, tmp_path / "copies"),
        job_list=tmp_path / JOB_LIST,
    )


def resume(services: Services) -> PullRequest:
    request = RunRequest(
        repo=REPO, issue_number=ISSUE_NUMBER, started_at=RESUMED, resume=True
    )
    return asyncio.run(run(request, services))


def failed_quality_review(timing: Timing = AT_ONCE) -> RoleTurn:
    """The quality reviewer's session ends with an error, so its job aborts."""
    return RoleTurn(
        QUALITY_REVIEWER,
        lambda _: [result_message(is_error=True, result="API Error: 500")],
        timing,
    )


def watched(turn: RoleTurn, seen: Callable[[], None]) -> RoleTurn:
    """The turn, which calls `seen` as the role starts."""

    def play(cwd: Path) -> list[RawMessage]:
        seen()
        return turn.play(cwd)

    return replace(turn, play=play)


def stop_in_the_round(github: FakeGitHub, remote: Path, tmp_path: Path) -> None:
    """Runs a run that stops in its round: the implementer and the doc reviewer
    finish, and then the quality reviewer's job aborts."""
    doc_review_ended = asyncio.Event()
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            doc_reviewer_turn(timing=Timing(ended=doc_review_ended)),
            failed_quality_review(Timing(waits_for=doc_review_ended)),
        ]
    )
    with pytest.raises(RunEndedError):
        start_run(run_services(github, roles, remote, tmp_path))


def test_resumed_run_carries_on_only_the_job_that_stopped(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_round(github, remote, tmp_path)
    statuses: list[str | None] = []
    roles = ScriptedQuery(
        [
            watched(
                quality_reviewer_turn([]),
                lambda: statuses.append(board_status(github)),
            )
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # FR-381-2, TD-381-6: the implementer's and the doc reviewer's jobs finished, so
    # they hand back what they handed back before, and only the quality reviewer's job
    # runs again.
    assert [call.role for call in roles.calls] == [QUALITY_REVIEWER]
    log = run_git("log", "--format=%s", RUN_BRANCH, cwd=remote).splitlines()
    assert log.count("Add the tiles") == 1
    # FR-381-9: the issue is in In development by the time the stopped job carries
    # on, though the stopped run left it in Needs attention.
    assert statuses == ["In development"]
    [opened] = github.pull_requests
    # FR-381-3.
    assert opened.head == RUN_BRANCH


def test_run_resumed_twice_carries_on_from_its_second_stop(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_round(github, remote, tmp_path)
    stops_again = ScriptedQuery([failed_quality_review()])
    with pytest.raises(RunEndedError):
        resume(run_services(github, stops_again, remote, tmp_path))
    roles = ScriptedQuery([quality_reviewer_turn([])])

    resume(run_services(github, roles, remote, tmp_path))

    # FR-381-12, FR-381-2.
    assert [call.role for call in roles.calls] == [QUALITY_REVIEWER]
    [opened] = github.pull_requests
    # FR-381-3.
    assert opened.head == RUN_BRANCH


def test_resumed_run_resumes_the_implementer_that_finished_before_the_stop(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_round(github, remote, tmp_path)
    roles = ScriptedQuery(
        [
            quality_reviewer_turn(
                [finding("important", "The deal skips the last player.")]
            ),
            implementer_turn({"RULES.md": "Rules\n"}, "Deal to every player"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    [options] = roles.options_of(IMPLEMENTER.name)
    # FR-381-2, TD-3: the implementer's finished job handed back its session, which
    # its answer to the round resumes.
    assert options.resume == IMPLEMENTER_SESSION
    # FR-381-2.
    assert len(roles.options_of(FIX_VALIDATOR)) == 1
    [opened] = github.pull_requests
    # FR-381-3.
    assert opened.head == RUN_BRANCH
