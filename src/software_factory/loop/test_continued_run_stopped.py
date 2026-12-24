"""Tests of a continuation that stopped partway: a resume of it, and another fix request
that takes in its own."""

import json
import shutil
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    board_status,
    fake_github,
    issue_comments,
)
from software_factory.loop.test_continued_run import (
    FIRST_FIX,
    FIRST_ID,
    JOB_LIST,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    finish_a_run,
    handed_back,
    job_lines,
    resume,
    run_services,
    working_copy,
)
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import RESUMED_RUN_NOTICE

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.roles.fake_agent_sdk import RawMessage

SECOND_ID = "fix-request-2"
SECOND_FIX = "The rules page still says 6 tiles.\n\nIt has to say 7."
HALF_DONE = "RULES.md"


def stop_in_the_answer(
    github: FakeGitHub, author: Path, remote: Path, tmp_path: Path
) -> None:
    """Continues a finished run whose implementer writes a file, and then its session
    ends with an error. Then takes the project's environment out of the working copy, as
    a new SFE would have none of what the stopped one built."""
    finish_a_run(github, author, remote, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)

    def stops(cwd: Path) -> list[RawMessage]:
        (cwd / HALF_DONE).write_text("Half done\n")
        return [result_message(is_error=True, result="API Error: 500")]

    roles = ScriptedQuery([RoleTurn(IMPLEMENTER.name, stops)])
    resume(run_services(github, roles, remote, tmp_path))
    assert len(roles.calls) == 1
    (working_copy(tmp_path) / ".git" / "setup-ran").unlink()


def copies_made(tmp_path: Path) -> int:
    return sum(
        len(handed_back(tmp_path, "working_copy", fix_request))
        for fix_request in (FIRST_ID, SECOND_ID)
    )


def test_resumed_continuation_carries_on_the_answer_in_the_copy_it_left(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_answer(github, author, remote, tmp_path)
    kept: list[bool] = []
    setup_ran: list[bool] = []
    statuses: list[str | None] = []

    def looks(cwd: Path) -> None:
        kept.append((cwd / HALF_DONE).exists())
        setup_ran.append((cwd / ".git" / "setup-ran").exists())
        statuses.append(board_status(github))

    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}, looks))

    resume(run_services(github, roles, remote, tmp_path))

    # FR-381-2: only the job that didn't finish is carried on, in the copy the stopped
    # continuation made.
    assert [call.role for call in roles.calls] == [IMPLEMENTER.name, FIX_VALIDATOR]
    assert kept == [True]
    assert copies_made(tmp_path) == 1
    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # FR-744-1.
    assert FIRST_FIX in prompt
    # TR-381-4.
    assert prompt.startswith(RESUMED_RUN_NOTICE)
    # TR-526-1.
    assert setup_ran == [True]
    # FR-381-9.
    assert statuses == ["In development"]


def test_continuation_stopped_while_it_made_its_copy_makes_the_copy_from_the_start(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_answer(github, author, remote, tmp_path)
    lines = job_lines(tmp_path)
    [start] = [
        place
        for place, line in enumerate(lines)
        if (line["line"], line.get("kind")) == ("start", "working_copy")
    ]
    # What a machine that stops while the copy is made leaves in the job list.
    (tmp_path / JOB_LIST).write_text(
        "".join(json.dumps(line) + "\n" for line in lines[: start + 1])
    )
    (working_copy(tmp_path) / "HALF-MADE.md").write_text("Half made\n")
    half_made: list[bool] = []

    def looks(cwd: Path) -> None:
        half_made.append((cwd / "HALF-MADE.md").exists())
        assert (cwd / "TILES.md").read_text() == "Tiles\n"

    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}, looks))

    resume(run_services(github, roles, remote, tmp_path))

    # TD-744-2: a copy whose job has no finish isn't whole.
    assert half_made == [False]
    assert copies_made(tmp_path) == 1


def test_newer_fix_request_takes_in_the_one_of_a_stopped_continuation(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_answer(github, author, remote, tmp_path)
    lines_before = [
        line for line in job_lines(tmp_path) if line.get("fix_request") == FIRST_ID
    ]
    ask_for_a_fix(tmp_path, SECOND_FIX)
    kept: list[bool] = []
    roles = ScriptedQuery(
        [
            answer_turn(
                {"TILES.md": "7 tiles\n"},
                lambda cwd: kept.append((cwd / HALF_DONE).exists()),
            ),
            fix_validator_turn({SECOND_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # FR-744-22.
    assert FIRST_FIX in prompt
    assert SECOND_FIX in prompt
    assert prompt.index(FIRST_FIX) < prompt.index(SECOND_FIX)
    assert "latest" in prompt.lower()
    # FR-744-17: the implementer declines a problem by the fix request's ID.
    assert SECOND_ID in prompt
    lines_after = [
        line for line in job_lines(tmp_path) if line.get("fix_request") == FIRST_ID
    ]
    # FR-744-12.
    assert lines_after == lines_before
    assert len(handed_back(tmp_path, "implementer", SECOND_ID)) == 1
    # TD-744-2: the stopped continuation left a whole copy, so none is made again.
    assert kept == [True]
    assert copies_made(tmp_path) == 1


def test_newer_fix_request_is_answered_after_one_whose_check_step_kept_failing(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    finish_a_run(github, author, remote, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    failing = ScriptedQuery(
        [
            answer_turn(
                {"TILES.md": "7 tiles\n"},
                lambda cwd: (cwd / ".git" / "broken").touch(),
            ),
            answer_turn({}),
            answer_turn({}),
        ]
    )
    resume(run_services(github, failing, remote, tmp_path))
    assert len(failing.calls) == 3
    ask_for_a_fix(tmp_path, SECOND_FIX)
    roles = accepted_answer(
        answer_turn({}, lambda cwd: (cwd / ".git" / "broken").unlink()), SECOND_ID
    )

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-12: the stopped continuation's jobs all had a finish, and its failed check
    # step doesn't end the newer one.
    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert len(handed_back(tmp_path, "implementer", FIRST_ID)) == 3
    [check] = handed_back(tmp_path, "check_step", SECOND_ID)
    assert check["failures"] == []
    # FR-744-22.
    assert FIRST_FIX in prompt
    assert SECOND_FIX in prompt


def test_newer_fix_request_is_answered_after_one_whose_last_check_ended(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    finish_a_run(github, author, remote, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    checked = ScriptedQuery(
        [
            answer_turn({"TILES.md": "7 tiles\n"}),
            fix_validator_turn({FIRST_ID: "The scores page still says 6."}),
            answer_turn({"SCORES.md": "7 tiles\n"}),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )
    resume(run_services(github, checked, remote, tmp_path))
    # FR-744-10, FR-14: the reason gives the last verdict, not the first check's.
    assert "The fix validator accepted the answer." in issue_comments(github)[-1]
    ask_for_a_fix(tmp_path, SECOND_FIX)
    roles = ScriptedQuery(
        [answer_turn({"RULES.md": "7 tiles\n"}), fix_validator_turn({SECOND_ID: None})]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-12.
    assert [call.role for call in roles.calls] == [IMPLEMENTER.name, FIX_VALIDATOR]
    assert len(handed_back(tmp_path, "fix_validator", FIRST_ID)) == 2
    assert len(handed_back(tmp_path, "fix_validator", SECOND_ID)) == 1


def test_newer_fix_request_leaves_out_one_whose_change_is_on_the_pr(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    finish_a_run(github, author, remote, tmp_path)
    [opening] = [
        line for line in job_lines(tmp_path) if line.get("kind") == "pull_request"
    ]
    ask_for_a_fix(tmp_path, FIRST_FIX)
    # It changes no file, so the run branch on GitHub already holds all its work.
    resume(run_services(github, accepted_answer(answer_turn({})), remote, tmp_path))
    # What a continuation that brought the PR up to date leaves: a finish of that job,
    # and no copies.
    with (tmp_path / JOB_LIST).open("a") as job_list:
        job_list.write(json.dumps(opening | {"fix_request": FIRST_ID}) + "\n")
    shutil.rmtree(tmp_path / "copies", ignore_errors=True)
    (tmp_path / "copies").mkdir()
    ask_for_a_fix(tmp_path, SECOND_FIX)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}), SECOND_ID)

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(IMPLEMENTER.name)
    # FR-744-22: only a continuation that stopped partway has its fix request counted
    # as part of the latest one.
    assert SECOND_FIX in prompt
    assert FIRST_FIX not in prompt
    # TD-744-2: the copies were removed after the first continuation's change was on the
    # PR, so the copy is made again.
    assert len(handed_back(tmp_path, "working_copy", SECOND_ID)) == 1
