"""Tests of a resumed run that carries on the implementer's job that stopped, and of
the project setup in the working copy as a resume starts."""

import asyncio
import json
import re
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.fake_role_users import fake_role_users
from software_factory.github.fake_github import REPO
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    RUN_BRANCH,
    STARTED,
    SeenReviewCopies,
    board_status,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    issue_comments,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.copies import working_copy_path
from software_factory.loop.run import RunEndedError, RunRequest, run
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import RESUMED_RUN_NOTICE, RoleRunner

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.github.pull_request import PullRequest
    from software_factory.loop.run import Services
    from software_factory.roles.fake_agent_sdk import RawMessage

JOB_LIST = "jobs.jsonl"
RESUMED = STARTED + timedelta(days=1)
# The project setup leaves a mark in the copy's .git folder, which git doesn't count as
# a changed file, and fails when the copy's .git folder holds `setup-fails`.
SETUP_MAKEFILE = (
    "setup:\n\t@test ! -e .git/setup-fails\n\t@touch .git/setup-ran\n\n"
    "check:\n\t@true\n\ntest:\n\t@true\n"
)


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


def working_copy(tmp_path: Path) -> Path:
    return working_copy_path(tmp_path / "copies", REPO)


def stop_in_the_implementers_job(
    github: FakeGitHub, author: Path, remote: Path, tmp_path: Path
) -> None:
    """Runs a run whose implementer writes a file, and then its session ends with an
    error. Then takes the project's environment out of the working copy, as a new SFE
    would have none of what the stopped one built."""
    push_files(author, {"Makefile": SETUP_MAKEFILE})

    def stops(cwd: Path) -> list[RawMessage]:
        (cwd / "TILES.md").write_text("Tiles\n")
        return [result_message(is_error=True, result="API Error: 500")]

    roles = ScriptedQuery([RoleTurn(IMPLEMENTER.name, stops)])
    with pytest.raises(RunEndedError):
        start_run(run_services(github, roles, remote, tmp_path))
    (working_copy(tmp_path) / ".git" / "setup-ran").unlink()


def done_with_no_new_change(environment: list[bool]) -> RoleTurn:
    """The implementer hands back its result and changes no file, after it notes
    whether its copy holds the project's environment."""
    done = implementer_turn({}, "Add the tiles")

    def play(cwd: Path) -> list[RawMessage]:
        environment.append((cwd / ".git" / "setup-ran").exists())
        return done.play(cwd)

    return replace(done, play=play)


def test_resumed_run_carries_on_the_implementer_from_its_transcript(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_implementers_job(github, author, remote, tmp_path)
    lines = [
        json.loads(text) for text in (tmp_path / JOB_LIST).read_text().splitlines()
    ]
    [start] = [
        each
        for each in lines
        if each["line"] == "start" and each["kind"] == "implementer"
    ]
    project_key = re.sub(r"[^A-Za-z0-9]", "-", start["copy"])
    transcript = tmp_path / "run" / "transcripts" / project_key
    transcript.mkdir(parents=True)
    reply = {"type": "assistant", "message": {"role": "assistant", "content": "On it."}}
    (transcript / f"{start['session_id']}.jsonl").write_text(json.dumps(reply) + "\n")
    environment: list[bool] = []
    roles = ScriptedQuery(
        [
            done_with_no_new_change(environment),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    [options] = roles.options_of(IMPLEMENTER.name)
    # TD-381-3.
    assert options.resume == start["session_id"]
    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-381-4.
    assert prompt.startswith(RESUMED_RUN_NOTICE)
    # TR-526-1.
    assert environment == [True]
    [opened] = github.pull_requests
    # FR-381-3.
    assert opened.head == RUN_BRANCH


def test_resumed_implementers_job_keeps_the_changes_the_stopped_run_committed(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_implementers_job(github, author, remote, tmp_path)
    pushed = run_git("rev-parse", RUN_BRANCH, cwd=remote)
    environment: list[bool] = []
    seen = SeenReviewCopies(tmp_path / "seen")
    roles = ScriptedQuery(
        [
            done_with_no_new_change(environment),
            quality_reviewer_turn([], seen),
            doc_reviewer_turn(),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # TR-526-1: the implementer's job started no session the run folder has a
    # transcript of, so the role starts again in the working copy.
    assert environment == [True]
    [review_copy] = seen.copies
    # TR-3: the implementer wrote TILES.md before the stop, and the stopped run
    # committed it.
    assert "TILES.md" in run_git("status", "--porcelain", cwd=review_copy)
    [opened] = github.pull_requests
    # FR-381-3: the resumed run's work goes on from the run branch the stopped run
    # put on GitHub.
    assert opened.head == RUN_BRANCH
    assert run_git("merge-base", pushed, RUN_BRANCH, cwd=remote) == pushed


def test_resumed_run_ends_when_the_project_setup_fails_in_the_working_copy(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_implementers_job(github, author, remote, tmp_path)
    (working_copy(tmp_path) / ".git" / "setup-fails").touch()
    comments = len(issue_comments(github))
    roles = ScriptedQuery([])

    with pytest.raises(RunEndedError):
        resume(run_services(github, roles, remote, tmp_path))

    # FR-645-1, FR-80.
    assert roles.calls == []
    # FR-13.
    assert board_status(github) == "Needs attention"
    # FR-14.
    assert len(issue_comments(github)) == comments + 1
