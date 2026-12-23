"""Tests of what a continuation leaves when it ends, and of what a later resume of the
run then does."""

import asyncio
import json
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.github.fake_github import REPO
from software_factory.loop.conftest import (
    IMPLEMENTER_SESSION,
    ISSUE_NUMBER,
    RUN_BRANCH,
    board_status,
    fake_github,
    push_settings,
)
from software_factory.loop.run import RunEndedError, RunRequest, run
from software_factory.loop.test_continued_run import (
    CONTINUED,
    FIRST_FIX,
    FIRST_ID,
    FIX_REQUESTS,
    JOB_LIST,
    answer_turn,
    ask_for_a_fix,
    finish_a_run,
    job_lines,
    resume,
    run_services,
    working_copy,
)
from software_factory.loop.test_continued_run_stopped import (
    HALF_DONE,
    SECOND_FIX,
    stop_in_the_answer,
)
from software_factory.loop.test_run_protected_files import (
    RUFF_REASON,
    SETTINGS,
    gives_reasons,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import CARRY_ON, RESUMED_RUN_NOTICE

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.loop.run import Services


def test_continuation_that_stops_leaves_its_change_only_in_the_kept_copy(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_answer(github, author, remote, tmp_path)

    [opening] = [
        line for line in job_lines(tmp_path) if line.get("kind") == "pull_request"
    ]
    assert isinstance(opening["handed_back"], dict)
    # FR-744-11.
    on_github = run_git("rev-parse", RUN_BRANCH, cwd=remote)
    assert on_github == opening["handed_back"]["commit"]
    # TR-524-2.
    assert (working_copy(tmp_path) / HALF_DONE).exists()


def test_answered_fix_request_that_isnt_on_the_pr_leaves_the_run_branch_on_github(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    finish_a_run(github, author, remote, tmp_path)
    before = run_git("rev-parse", RUN_BRANCH, cwd=remote)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = ScriptedQuery([answer_turn({"TILES.md": "7 tiles\n"})])

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-11.
    assert run_git("rev-parse", RUN_BRANCH, cwd=remote) == before
    # TR-524-2.
    assert (working_copy(tmp_path) / "TILES.md").read_text() == "7 tiles\n"


def test_new_fix_request_isnt_given_as_a_job_that_stopped(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_answer(github, author, remote, tmp_path)
    ask_for_a_fix(tmp_path, SECOND_FIX)
    roles = ScriptedQuery([answer_turn({"TILES.md": "7 tiles\n"})])

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-524-4.
    assert prompt.startswith(RESUMED_RUN_NOTICE)
    assert SECOND_FIX in prompt
    assert CARRY_ON not in prompt


def test_stopped_answer_is_carried_on_without_its_message_again(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    finish_a_run(github, author, remote, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    failed = RoleTurn(
        IMPLEMENTER.name,
        lambda _: [result_message(is_error=True, result="API Error: 500")],
    )
    stopped = ScriptedQuery([failed])
    resume(run_services(github, stopped, remote, tmp_path))
    [given] = stopped.prompts_of(IMPLEMENTER.name)
    [transcript] = (tmp_path / "transcripts").glob(f"*/{IMPLEMENTER_SESSION}.jsonl")
    message = {"type": "user", "message": {"role": "user", "content": given}}
    with transcript.open("a") as lines:
        lines.write(json.dumps(message) + "\n")
    roles = ScriptedQuery([answer_turn({"TILES.md": "7 tiles\n"})])

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-524-3.
    assert CARRY_ON in prompt
    assert FIRST_FIX not in prompt


def test_resume_with_each_fix_request_done_keeps_the_issues_status(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    finish_a_run(github, author, remote, tmp_path)
    [opening] = [
        line for line in job_lines(tmp_path) if line.get("kind") == "pull_request"
    ]
    with (tmp_path / JOB_LIST).open("a") as job_list:
        job_list.write(json.dumps(opening | {"fix_request": FIRST_ID}) + "\n")
    ask_for_a_fix(tmp_path, FIRST_FIX)
    status = board_status(github)
    roles = ScriptedQuery([])

    resume(run_services(github, roles, remote, tmp_path))

    # FR-381-2.
    assert roles.calls == []
    # FR-381-9: the run has no continuation whose change isn't on its PR.
    assert board_status(github) == status == "In review"


def test_protected_file_a_continuation_changed_starts_no_job_of_the_issues_work(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_settings(author, SETTINGS)
    github = fake_github()
    finish_a_run(github, author, remote, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    answer = gives_reasons(
        answer_turn({"ruff.toml": "line-length = 120\n"}), {"ruff.toml": RUFF_REASON}
    )
    resume(run_services(github, ScriptedQuery([answer]), remote, tmp_path))
    roles = ScriptedQuery([])

    resume(run_services(github, roles, remote, tmp_path))

    # FR-381-2: the protected file isn't part of the issue's work, so the decision
    # reviewer has no job there that didn't finish.
    assert roles.calls == []


def test_fix_request_that_doesnt_fit_its_schema_ends_the_resume(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    finish_a_run(github, author, remote, tmp_path)
    (tmp_path / FIX_REQUESTS).write_text('{"text": "Hand out 7 tiles."}\n')
    roles = ScriptedQuery([])

    with pytest.raises(RunEndedError) as ended:
        start_resume(run_services(github, roles, remote, tmp_path))

    # TR-14.
    assert "Line 1 of the fix requests doesn't fit its schema" in str(ended.value)
    assert roles.calls == []


def start_resume(services: Services) -> None:
    request = RunRequest(
        repo=REPO, issue_number=ISSUE_NUMBER, started_at=CONTINUED, resume=True
    )
    asyncio.run(run(request, services))
