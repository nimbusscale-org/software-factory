"""Tests of how a resumed run reads its job list, and carries on a reviewer whose job
didn't finish."""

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
    AT_ONCE,
    RoleTurn,
    ScriptedQuery,
    Timing,
    result_message,
)
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER
from software_factory.roles.run import RESUMED_RUN_NOTICE, RoleRunner

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.github.pull_request import PullRequest
    from software_factory.loop.run import Services
    from software_factory.roles.fake_agent_sdk import RawMessage

JOB_LIST = "jobs.jsonl"
RESUMED = STARTED + timedelta(days=1)
# The project setup leaves a mark in the copy's .git folder, which git doesn't count
# as a changed file.
SETUP_MAKEFILE = (
    "setup:\n\t@test ! -e .git/setup-fails\n\t@touch .git/setup-ran\n\n"
    "check:\n\t@true\n\ntest:\n\t@true\n"
)
NOTES = "NOTES.md"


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


def failed_quality_review(timing: Timing = AT_ONCE) -> RoleTurn:
    """The quality reviewer writes notes in its copy, and then its session ends with an
    error."""

    def play(cwd: Path) -> list[RawMessage]:
        (cwd / NOTES).write_text("Look at the deal\n")
        return [result_message(is_error=True, result="API Error: 500")]

    return RoleTurn(QUALITY_REVIEWER, play, timing)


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


def job_lines(tmp_path: Path) -> list[dict[str, str]]:
    return [json.loads(text) for text in (tmp_path / JOB_LIST).read_text().splitlines()]


def test_resumed_run_carries_on_a_reviewer_in_the_copy_its_stopped_run_left(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": SETUP_MAKEFILE})
    github = fake_github()
    stop_in_the_round(github, remote, tmp_path)
    [start] = [
        line
        for line in job_lines(tmp_path)
        if line["line"] == "start" and line["kind"] == "quality_reviewer"
    ]
    copy = tmp_path / "copies" / "round-1" / "quality-reviewer"
    # A new SFE has none of what the stopped one's project setup built.
    (copy / ".git" / "setup-ran").unlink()
    project_key = re.sub(r"[^A-Za-z0-9]", "-", start["copy"])
    transcript = tmp_path / "run" / "transcripts" / project_key
    transcript.mkdir(parents=True)
    reply = {"type": "assistant", "message": {"role": "assistant", "content": "On it."}}
    (transcript / f"{start['session_id']}.jsonl").write_text(json.dumps(reply) + "\n")
    seen: list[tuple[bool, bool]] = []
    done = quality_reviewer_turn([])

    def play(cwd: Path) -> list[RawMessage]:
        seen.append(((cwd / NOTES).exists(), (cwd / ".git" / "setup-ran").exists()))
        return done.play(cwd)

    roles = ScriptedQuery([replace(done, play=play)])

    resume(run_services(github, roles, remote, tmp_path))

    [options] = roles.options_of(QUALITY_REVIEWER)
    [prompt] = roles.prompts_of(QUALITY_REVIEWER)
    # TD-381-3.
    assert options.resume == start["session_id"]
    # TR-381-4.
    assert prompt.startswith(RESUMED_RUN_NOTICE)
    [(kept_notes, setup_ran)] = seen
    # TD-381-2: it carries on in the review copy its stopped run left.
    assert kept_notes
    # TR-526-1.
    assert setup_ran


def test_resumed_run_counts_a_cut_off_last_line_of_its_job_list_as_not_written(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_round(github, remote, tmp_path)
    line = (
        '{"line": "finish", "kind": "quality_reviewer", "reason": "the deal \u2014 ok"'
    )
    # Cut inside the dash, a character of more than one byte.
    cut = line.encode()[: line.encode().index("\u2014".encode()) + 1]
    with (tmp_path / JOB_LIST).open("ab") as job_list:
        job_list.write(cut)
    roles = ScriptedQuery([quality_reviewer_turn([])])

    resume(run_services(github, roles, remote, tmp_path))

    # TD-381-6: a line a machine stop cut off holds no record, so its job runs again.
    assert [call.role for call in roles.calls] == [QUALITY_REVIEWER]
    finishes = [
        line
        for line in job_lines(tmp_path)
        if line["line"] == "finish" and line["kind"] == "quality_reviewer"
    ]
    assert len(finishes) == 1


def test_resumed_run_ends_when_a_line_of_its_job_list_doesnt_fit(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_round(github, remote, tmp_path)
    lines = (tmp_path / JOB_LIST).read_text().splitlines()
    lines.insert(1, json.dumps({"line": "finish", "kind": "deploy", "count": 1}))
    (tmp_path / JOB_LIST).write_text("\n".join(lines) + "\n")
    comments = len(issue_comments(github))
    roles = ScriptedQuery([quality_reviewer_turn([])])

    with pytest.raises(RunEndedError) as ended:
        resume(run_services(github, roles, remote, tmp_path))

    # TR-14.
    assert "Line 2 of the job list" in str(ended.value)
    assert roles.calls == []
    # FR-14.
    assert len(issue_comments(github)) == comments + 1


def test_reviewer_that_finished_first_keeps_its_copy_while_the_other_one_runs(
    remote: Path, tmp_path: Path
) -> None:
    doc_review_ended = asyncio.Event()
    doc_copy = tmp_path / "copies" / "round-1" / "doc-reviewer"
    kept: list[bool] = []
    done = quality_reviewer_turn([], timing=Timing(waits_for=doc_review_ended))

    def play(cwd: Path) -> list[RawMessage]:
        kept.append(doc_copy.is_dir())
        return done.play(cwd)

    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            doc_reviewer_turn(timing=Timing(ended=doc_review_ended)),
            replace(done, play=play),
        ]
    )

    start_run(run_services(fake_github(), roles, remote, tmp_path))

    # Bug: a reviewer's copy was removed as soon as it ended, before its finish was in
    # the job list, so a machine stop then left a run that couldn't be resumed.
    assert kept == [True]
    assert not doc_copy.exists()


def test_resume_whose_setup_fails_in_the_implementation_phase_pushes_its_work(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": SETUP_MAKEFILE})
    github = fake_github()

    def stops(cwd: Path) -> list[RawMessage]:
        (cwd / "TILES.md").write_text("Tiles\n")
        return [result_message(is_error=True, result="API Error: 500")]

    with pytest.raises(RunEndedError):
        start_run(
            run_services(
                github,
                ScriptedQuery([RoleTurn(IMPLEMENTER.name, stops)]),
                remote,
                tmp_path,
            )
        )
    copy = working_copy_path(tmp_path / "copies", REPO)
    # Work a machine stop would leave in the working copy, not on GitHub.
    (copy / "RULES.md").write_text("Rules\n")
    (copy / ".git" / "setup-fails").touch()

    with pytest.raises(RunEndedError):
        resume(run_services(github, ScriptedQuery([]), remote, tmp_path))

    # FR-34.
    files = run_git("ls-tree", "-r", "--name-only", RUN_BRANCH, cwd=remote)
    assert "RULES.md" in files.splitlines()
