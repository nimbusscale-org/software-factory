"""Tests of a finished run that carries on with a fix request, which its implementer
answers in its own session."""

import asyncio
import json
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING

from software_factory.conftest import make_author, run_git
from software_factory.fake_role_users import fake_role_users
from software_factory.github.fake_github import REPO
from software_factory.loop.conftest import (
    IMPLEMENTER_SESSION,
    ISSUE_NUMBER,
    RUN_BRANCH,
    STARTED,
    board_status,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    meet_the_contract,
    push_files,
    push_files_to,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.copies import working_copy_path
from software_factory.loop.run import RunEndedError, RunRequest, run
from software_factory.loop.shared_setups import name_from_path
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.loop.test_run_progress_comment import (
    ProgressGitHub,
    lines_of,
    progress_github,
)
from software_factory.roles.fake_agent_sdk import RoleTurn, ScriptedQuery
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import RESUMED_RUN_NOTICE, RoleRunner

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.loop.run import Services
    from software_factory.loop.shared_setups import SharedSetups
    from software_factory.roles.fake_agent_sdk import RawMessage

type Line = dict[str, JsonValue]

JOB_LIST = "jobs.jsonl"
FIX_REQUESTS = "fix-requests.jsonl"
CONTINUED = STARTED + timedelta(days=1)
FIRST_ID = "fix-request-1"
FIRST_FIX = "The deal hands out 6 tiles.\n\nIt has to hand out 7."
HOW_FIXED = "The deal now hands out 7 tiles."
# The project setup leaves a mark in the copy's .git folder, which git doesn't count as
# a changed file. `make check` fails while the .git folder holds `broken`.
MARKS_MAKEFILE = (
    "setup:\n\t@touch .git/setup-ran\n\n"
    "check:\n\t@test ! -e .git/broken\n\n"
    "test:\n\t@true\n"
)


def run_services(
    github: FakeGitHub, roles: ScriptedQuery, remote: Path, tmp_path: Path
) -> Services:
    """The services of a run, or of a resume of it, which share its run folder."""
    return replace(
        services(github, roles, remote, tmp_path / "copies"),
        runner=RoleRunner(roles, transcripts=tmp_path / "transcripts"),
        job_list=tmp_path / JOB_LIST,
        fix_requests=tmp_path / FIX_REQUESTS,
        progress=tmp_path / "progress.json",
        role_users=fake_role_users(tmp_path / "homes"),
    )


def working_copy(tmp_path: Path) -> Path:
    return working_copy_path(tmp_path / "copies", REPO)


def finish_a_run(
    github: FakeGitHub, author: Path, remote: Path, tmp_path: Path
) -> None:
    """Runs a run that opens its PR, and keeps a transcript of its implementer's session
    in the run folder."""
    push_files(author, {"Makefile": MARKS_MAKEFILE})
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    start_run(run_services(github, roles, remote, tmp_path))
    transcript = tmp_path / "transcripts" / name_from_path(working_copy(tmp_path))
    transcript.mkdir(parents=True, exist_ok=True)
    reply = {"type": "assistant", "message": {"role": "assistant", "content": "On it."}}
    (transcript / f"{IMPLEMENTER_SESSION}.jsonl").write_text(json.dumps(reply) + "\n")


def finished_run(_: SharedSetups, folder: Path) -> FakeGitHub:
    """Leaves a run that opened its PR, for a project that meets the project contract,
    on a fake GitHub that nothing changed before the run."""
    return run_on(fake_github(), folder)


def finished_run_with_progress(_: SharedSetups, folder: Path) -> FakeGitHub:
    """Leaves what `finished_run` does, on a fake GitHub that lets the progress comment
    be edited."""
    return run_on(progress_github(), folder)


def run_on(github: FakeGitHub, folder: Path) -> FakeGitHub:
    author = make_author(folder)
    meet_the_contract(author)
    finish_a_run(github, author, folder / "remote.git", folder)
    return github


def ask_for_a_fix(tmp_path: Path, text: str) -> None:
    line = {"text": text, "asked_at": CONTINUED.isoformat()}
    with (tmp_path / FIX_REQUESTS).open("a", encoding="utf-8") as fix_requests:
        fix_requests.write(json.dumps(line) + "\n")


def resume(services: Services) -> None:
    """Resumes the run, whether or not it ends with its change on the PR."""
    request = RunRequest(
        repo=REPO, issue_number=ISSUE_NUMBER, started_at=CONTINUED, resume=True
    )

    async def resumed() -> None:
        try:
            await run(request, services)
        except RunEndedError:
            return

    asyncio.run(resumed())


def answer_turn(
    files: Mapping[str, str | None], looks: Callable[[Path], None] = lambda _: None
) -> RoleTurn:
    """The implementer calls `looks` with its copy, writes `files`, and hands back that
    it fixed the fix request."""
    turn = implementer_turn(files, "Hand out 7 tiles")

    def play(cwd: Path) -> list[RawMessage]:
        looks(cwd)
        messages = turn.play(cwd)
        for message in messages:
            result = message.get("structured_output")
            if isinstance(result, dict):
                result["how_fixed"] = HOW_FIXED
        return messages

    return replace(turn, play=play)


def accepted_answer(answer: RoleTurn, fix_request: str = FIRST_ID) -> ScriptedQuery:
    """The implementer's turn `answer`, and then the fix validator accepts the answer to
    `fix_request`."""
    return ScriptedQuery([answer, fix_validator_turn({fix_request: None})])


def job_lines(tmp_path: Path) -> list[Line]:
    return [json.loads(text) for text in (tmp_path / JOB_LIST).read_text().splitlines()]


def handed_back(tmp_path: Path, kind: str, fix_request: str) -> list[Line]:
    """What each finished job of `kind` for the fix request handed back."""
    found = []
    for line in job_lines(tmp_path):
        if (line["line"], line.get("kind")) != ("finish", kind):
            continue
        if line["fix_request"] == fix_request:
            assert isinstance(line["handed_back"], dict)
            found.append(line["handed_back"])
    return found


def test_finished_runs_implementer_answers_the_fix_request_in_its_own_session(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    resume(run_services(github, roles, remote, tmp_path))

    # FR-381-2: each job of the issue's work had finished, so none runs again.
    assert [call.role for call in roles.calls] == [IMPLEMENTER.name, FIX_VALIDATOR]
    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # FR-744-1.
    assert FIRST_FIX in prompt
    # FR-744-17: the implementer declines a problem by the fix request's ID.
    assert FIRST_ID in prompt
    [options] = roles.options_of(IMPLEMENTER.name)
    # TD-3.
    assert options.resume == IMPLEMENTER_SESSION
    [answer] = handed_back(tmp_path, "implementer", FIRST_ID)
    result = answer["result"]
    assert isinstance(result, dict)
    # TD-381-4.
    assert result["how_fixed"] == HOW_FIXED


def test_continuation_makes_the_removed_working_copy_again_from_the_run_branch(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, author, remote = shared_setups.copy_of(finished_run, tmp_path)
    run_git("fetch", "--quiet", "origin", RUN_BRANCH, cwd=author)
    run_git("switch", "--quiet", "--create", RUN_BRANCH, "FETCH_HEAD", cwd=author)
    push_files_to(author, {"OWNER.md": "The owner's commit\n"}, RUN_BRANCH)
    on_github = run_git("rev-parse", RUN_BRANCH, cwd=remote)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    copies: list[Path] = []
    heads: list[str] = []
    setup_ran: list[bool] = []
    statuses: list[str | None] = []

    def looks(cwd: Path) -> None:
        copies.append(cwd)
        heads.append((cwd / ".git" / "HEAD").read_text().strip())
        assert (cwd / "TILES.md").read_text() == "Tiles\n"
        assert (cwd / "OWNER.md").read_text() == "The owner's commit\n"
        setup_ran.append((cwd / ".git" / "setup-ran").exists())
        statuses.append(board_status(github))

    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}, looks))

    resume(run_services(github, roles, remote, tmp_path))

    # TD-744-2.
    assert copies == [working_copy(tmp_path)]
    assert heads == [f"ref: refs/heads/{RUN_BRANCH}"]
    # TD-527-2: the copy's job hands back the commit the copy starts from.
    [made] = handed_back(tmp_path, "working_copy", FIRST_ID)
    assert made["commit"] == on_github
    # TR-526-1.
    assert setup_ran == [True]
    # FR-381-9.
    assert statuses == ["In development"]
    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    notice = prompt[: prompt.index(FIRST_FIX)]
    # TR-381-4: the copy was made again, so only the run branch's files were kept.
    assert "new SFE" in notice
    assert "run branch" in notice
    assert RESUMED_RUN_NOTICE not in prompt


def test_answer_that_changes_no_file_goes_through_the_whole_check_step(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = ScriptedQuery(
        [
            answer_turn({}, lambda cwd: (cwd / ".git" / "broken").touch()),
            answer_turn({}, lambda cwd: (cwd / ".git" / "broken").unlink()),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-3, FR-794-1: a failed check step goes back to the implementer, as it does
    # after an answer to a finding.
    assert len(roles.prompts_of(IMPLEMENTER.name)) == 2
    assert "`make check`" in roles.prompts_of(IMPLEMENTER.name)[1]
    checks = handed_back(tmp_path, "check_step", FIRST_ID)
    assert [bool(check["failures"]) for check in checks] == [True, False]


def test_each_reason_of_a_fix_request_declined_twice_reaches_the_fix_validator(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    reasons = ["A deal of 6 is right.", "The rules want blue tiles."]
    answer = implementer_turn(
        {}, "Decline", declined=[(FIRST_ID, reason) for reason in reasons]
    )
    roles = accepted_answer(answer)

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(FIX_VALIDATOR)
    # Bug: only the last reason was kept when a result listed one ID more than once, so
    # the fix validator was told that the other problem was fixed.
    assert [reason in prompt for reason in reasons] == [True, True]


def test_progress_comment_names_the_implementers_job_of_answering_a_fix_request(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run_with_progress, tmp_path)
    assert isinstance(github, ProgressGitHub)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = ScriptedQuery(
        [
            answer_turn({"TILES.md": "6 or 7 tiles\n"}),
            fix_validator_turn({FIRST_ID: "The deal still hands out 6 tiles."}),
            answer_turn({"TILES.md": "7 tiles\n"}),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # FR-745-9: the second answer is to the fix request too.
    assert len(lines_of(github.progress(), "Implementer, the issue's work")) == 1
    assert len(lines_of(github.progress(), "Implementer, a fix request")) == 2
