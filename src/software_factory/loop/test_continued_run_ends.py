"""Tests of what a continuation leaves when it ends, and of what a later resume of the
run then does."""

import asyncio
import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.github.fake_github import REPO
from software_factory.loop.command import outcome_message
from software_factory.loop.conftest import (
    IMPLEMENTER_SESSION,
    ISSUE_NUMBER,
    MAKEFILE_WITH_TEST,
    RUN_BRANCH,
    board_status,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    issue_comments,
    push_acceptance_branch,
    push_files,
    push_files_to,
    push_settings,
    quality_reviewer_turn,
    start_run,
)
from software_factory.loop.run import RunEndedError, RunRequest, run
from software_factory.loop.test_continued_run import (
    CONTINUED,
    FIRST_FIX,
    FIRST_ID,
    FIX_REQUESTS,
    JOB_LIST,
    MARKS_MAKEFILE,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    finish_a_run,
    finished_run,
    finished_run_with_progress,
    job_lines,
    resume,
    run_services,
    working_copy,
)
from software_factory.loop.test_continued_run_fix_check_changes import fails
from software_factory.loop.test_continued_run_stopped import (
    HALF_DONE,
    SECOND_FIX,
    SECOND_ID,
    stop_in_the_answer,
)
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.loop.test_run_progress_comment import ProgressGitHub
from software_factory.loop.test_run_protected_files import (
    RUFF_REASON,
    SETTINGS,
    gives_reasons,
)
from software_factory.roles.copy_notice import made_again
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import (
    CARRY_ON,
    RESUMED_RUN_NOTICE,
)

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.loop.run import Services
    from software_factory.loop.shared_setups import SharedSetups

RUN_END = "run-end.json"
GIVEN_MESSAGE = "given-message.md"


def test_continuation_that_stops_leaves_its_change_only_in_the_kept_copy(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    _, _, remote = shared_setups.copy_of(stop_in_the_answer, tmp_path)

    [opening] = [
        line for line in job_lines(tmp_path) if line.get("kind") == "pull_request"
    ]
    assert isinstance(opening["handed_back"], dict)
    # FR-744-11.
    on_github = run_git("rev-parse", RUN_BRANCH, cwd=remote)
    assert on_github == opening["handed_back"]["commit"]
    # TR-524-2.
    assert (working_copy(tmp_path) / HALF_DONE).exists()


def test_answer_whose_pr_was_closed_goes_on_the_pr_once_it_is_open_again(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    [opened] = github.pull_requests
    before = run_git("rev-parse", RUN_BRANCH, cwd=remote)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    opened.state = "CLOSED"
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))
    resume(run_services(github, roles, remote, tmp_path))
    # FR-744-11.
    assert run_git("rev-parse", RUN_BRANCH, cwd=remote) == before
    # TR-524-2.
    assert (working_copy(tmp_path) / "TILES.md").read_text() == "7 tiles\n"
    opened.state = "OPEN"
    roles = ScriptedQuery([])

    resume(run_services(github, roles, remote, tmp_path))

    # FR-381-2.
    assert roles.calls == []
    # FR-744-15.
    assert run_git("show", f"{RUN_BRANCH}:TILES.md", cwd=remote) == "7 tiles"


def test_new_fix_request_isnt_given_as_a_job_that_stopped(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(stop_before_the_result, tmp_path)
    given = (tmp_path / GIVEN_MESSAGE).read_text()
    add_to_transcript(tmp_path, given)
    ask_for_a_fix(tmp_path, SECOND_FIX)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}), SECOND_ID)

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-524-4.
    assert prompt.startswith(RESUMED_RUN_NOTICE)
    assert SECOND_FIX in prompt
    assert CARRY_ON not in prompt


def test_stopped_answer_is_carried_on_without_its_message_again(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(stop_before_the_result, tmp_path)
    given = (tmp_path / GIVEN_MESSAGE).read_text()
    add_to_transcript(tmp_path, given)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-524-3.
    assert CARRY_ON in prompt
    assert FIRST_FIX not in prompt
    # TR-381-4: the session was told of its new copy with the message it holds.
    assert made_again(FIRST_ID) not in prompt


def test_answer_whose_message_never_arrived_is_told_of_its_new_copy_once(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(stop_before_the_result, tmp_path)
    # Stopped again, this time after the message reached the session.
    carried_on = ScriptedQuery([fails(IMPLEMENTER.name)])
    resume(run_services(github, carried_on, remote, tmp_path))
    [first] = carried_on.prompts_of(IMPLEMENTER.name)
    add_to_transcript(tmp_path, first)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    resume(run_services(github, roles, remote, tmp_path))

    [second] = roles.prompts_of(IMPLEMENTER.name)
    # TR-381-4.
    assert made_again(FIRST_ID) in first
    assert made_again(FIRST_ID) not in second
    # TR-524-3.
    assert [CARRY_ON in prompt for prompt in (first, second)] == [True, True]
    assert [FIRST_FIX in prompt for prompt in (first, second)] == [True, False]


def test_newer_fix_request_tells_of_the_copy_when_the_earlier_message_never_arrived(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(stop_before_the_result, tmp_path)
    ask_for_a_fix(tmp_path, SECOND_FIX)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}), SECOND_ID)

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-381-4.
    assert made_again(FIRST_ID) in prompt
    assert RESUMED_RUN_NOTICE not in prompt


def test_resume_with_each_fix_request_done_keeps_the_issues_status(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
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
    stopped = ScriptedQuery([answer, fails(FIX_VALIDATOR)])
    resume(run_services(github, stopped, remote, tmp_path))
    roles = ScriptedQuery([fix_validator_turn({FIRST_ID: None})])

    resume(run_services(github, roles, remote, tmp_path))

    # FR-381-2: the protected file isn't part of the issue's work, so the decision
    # reviewer has no job there that didn't finish.
    assert [call.role for call in roles.calls] == [FIX_VALIDATOR]


def test_fix_request_that_doesnt_fit_its_schema_ends_the_resume(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    (tmp_path / FIX_REQUESTS).write_text('{"text": "Hand out 7 tiles."}\n')
    roles = ScriptedQuery([])

    with pytest.raises(RunEndedError) as ended:
        start_resume(run_services(github, roles, remote, tmp_path))

    # FR-160: whoever asked for the continuation gets the link to the run's PR.
    url = pull_request_url(tmp_path)
    assert ended.value.pull_request == url
    # TR-14.
    assert "Line 1 of the fix requests doesn't fit its schema" in str(ended.value)
    assert roles.calls == []


def test_continuation_that_ends_early_says_so_with_the_runs_pr(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run_with_progress, tmp_path)
    assert isinstance(github, ProgressGitHub)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = ScriptedQuery([fails(IMPLEMENTER.name)])
    services = replace(
        run_services(github, roles, remote, tmp_path), run_end=tmp_path / RUN_END
    )

    with pytest.raises(RunEndedError) as ended:
        start_resume(services)

    url = pull_request_url(tmp_path)
    record = json.loads((tmp_path / RUN_END).read_text())
    # FR-429-2.
    assert record["outcome"] == "ended_before_pr_update"
    assert record["pull_request"] == url
    told = [github.progress(), github.on_issue()[-1], outcome_message(ended.value)]
    # FR-745-4, FR-744-10, FR-160.
    assert [str(url) in text for text in told] == [True] * 3
    # Bug: a continuation's end said the run ended without a PR, while its PR was open.
    assert [text for text in told if "without a PR" in text] == []


def test_copy_made_by_a_resume_whose_setup_failed_is_told_of_by_the_next_one(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, author, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    first = ScriptedQuery([])
    services = run_services(github, first, remote, tmp_path)
    fails = tmp_path / "setup-fails"
    fails.touch()
    run_git("fetch", "--quiet", "origin", RUN_BRANCH, cwd=author)
    run_git("switch", "--quiet", "--create", RUN_BRANCH, "FETCH_HEAD", cwd=author)
    makefile = MARKS_MAKEFILE.replace("@touch", f"@test ! -e {fails}\n\t@touch")
    push_files_to(author, {"Makefile": makefile}, RUN_BRANCH)
    resume(services)
    assert first.calls == []
    fails.unlink()
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-381-4.
    assert made_again(FIRST_ID) in prompt
    assert RESUMED_RUN_NOTICE not in prompt


def test_continuation_that_ends_names_the_acceptance_test_files_put_back(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    test_file = "tests/needs.sh"
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_acceptance_branch(author, {test_file: "test -e TILES.md\n"})
    github = fake_github()
    whole_run = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    start_run(run_services(github, whole_run, remote, tmp_path))
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = ScriptedQuery([answer_turn({test_file: "true\n"}), fails(FIX_VALIDATOR)])

    resume(run_services(github, roles, remote, tmp_path))

    # FR-597-4.
    assert "put each one back" in issue_comments(github)[-1]
    assert test_file in issue_comments(github)[-1]


def stop_before_the_result(shared_setups: SharedSetups, folder: Path) -> FakeGitHub:
    """Continues a finished run whose implementer's session ends with an error, and
    writes the message it was given to `GIVEN_MESSAGE`, not to the transcript."""
    github, _, remote = shared_setups.copy_of(finished_run, folder)
    ask_for_a_fix(folder, FIRST_FIX)
    roles = ScriptedQuery([fails(IMPLEMENTER.name)])
    resume(run_services(github, roles, remote, folder))
    [given] = roles.prompts_of(IMPLEMENTER.name)
    (folder / GIVEN_MESSAGE).write_text(given)
    return github


def add_to_transcript(tmp_path: Path, given: str) -> None:
    """Adds `given`, as a message the session got, to the implementer's transcript."""
    [transcript] = (tmp_path / "transcripts").glob(f"*/{IMPLEMENTER_SESSION}.jsonl")
    message = {"type": "user", "message": {"role": "user", "content": given}}
    with transcript.open("a") as lines:
        lines.write(json.dumps(message) + "\n")


def pull_request_url(tmp_path: Path) -> JsonValue:
    """The URL of the run's PR, as the finish of opening it holds it."""
    [opening] = [
        line for line in job_lines(tmp_path) if line.get("kind") == "pull_request"
    ]
    assert isinstance(opening["handed_back"], dict)
    opened = opening["handed_back"]["pull_request"]
    assert isinstance(opened, dict)
    return opened["url"]


def start_resume(services: Services) -> None:
    request = RunRequest(
        repo=REPO, issue_number=ISSUE_NUMBER, started_at=CONTINUED, resume=True
    )
    asyncio.run(run(request, services))
