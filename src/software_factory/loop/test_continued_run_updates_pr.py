"""Tests that a continuation puts its work on the PR the run opened, and records it."""

import asyncio
import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.github.fake_github import REPO
from software_factory.github.pull_request import OpenedPullRequestError
from software_factory.loop.conftest import (
    FACTORY_VERSION,
    ISSUE_NUMBER,
    RUN_BRANCH,
    RUN_FOLDER,
    board_status,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    push_settings,
    quality_reviewer_turn,
    start_run,
)
from software_factory.loop.run import RunEndedError, RunRequest, run
from software_factory.loop.test_continued_run import (
    CONTINUED,
    FIRST_FIX,
    FIRST_ID,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    finished_run,
    handed_back,
    job_lines,
    run_services,
)
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.loop.test_run_protected_files import (
    PR_HEADING,
    RUFF_REASON,
    SETTINGS,
    gives_reasons,
)
from software_factory.roles.fake_agent_sdk import RoleTurn, ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.github.pull_request import PullRequest
    from software_factory.loop.run import Services
    from software_factory.loop.shared_setups import SharedSetups
    from software_factory.roles.fake_agent_sdk import RawMessage

RUN_END = "run-end.json"
STILL_SIX = "The deal still hands out 6 tiles when there are 5 players."
STILL_SIX_AGAIN = "The second fix hands out 6 tiles when there are 3 players."


def continue_run(services: Services) -> PullRequest:
    """Resumes the run, and hands back its PR. Raises what ends the run otherwise."""
    request = RunRequest(
        repo=REPO, issue_number=ISSUE_NUMBER, started_at=CONTINUED, resume=True
    )
    return asyncio.run(run(request, services))


def recording(
    github: FakeGitHub, roles: ScriptedQuery, remote: Path, tmp_path: Path
) -> Services:
    """The services of a resume that records how it ended. It keeps no progress comment,
    whose last update would be one more change on GitHub in the record."""
    return replace(
        run_services(github, roles, remote, tmp_path),
        run_end=tmp_path / RUN_END,
        progress=None,
    )


def run_end(tmp_path: Path) -> dict[str, JsonValue]:
    record: dict[str, JsonValue] = json.loads((tmp_path / RUN_END).read_text())
    return record


def with_fields(turn: RoleTurn, fields: dict[str, JsonValue]) -> RoleTurn:
    """The implementer's turn, with `fields` in place of its result's own."""

    def play(cwd: Path) -> list[RawMessage]:
        messages = turn.play(cwd)
        for message in messages:
            result = message.get("structured_output")
            if isinstance(result, dict):
                result.update(fields)
        return messages

    return replace(turn, play=play)


def rejected_twice() -> ScriptedQuery:
    """The fix validator accepts neither of the implementer's two answers."""
    return ScriptedQuery(
        [
            answer_turn({"TILES.md": "6 or 7 tiles\n"}),
            fix_validator_turn({FIRST_ID: STILL_SIX}),
            answer_turn({"TILES.md": "7 tiles\n"}),
            fix_validator_turn({FIRST_ID: STILL_SIX_AGAIN}),
        ]
    )


@pytest.mark.parametrize("accepted", [True, False], ids=["accepted", "not accepted"])
def test_answer_goes_on_the_runs_pr_once_its_last_check_ends(
    shared_setups: SharedSetups, tmp_path: Path, *, accepted: bool
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = (
        accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))
        if accepted
        else rejected_twice()
    )

    pull_request = continue_run(recording(github, roles, remote, tmp_path))

    # FR-744-15.
    assert run_git("show", f"{RUN_BRANCH}:TILES.md", cwd=remote) == "7 tiles"
    assert [opened.id for opened in github.pull_requests] == [pull_request.id]
    [finish] = handed_back(tmp_path, "pull_request", FIRST_ID)
    # TD-527-2.
    assert finish["commit"] == run_git("rev-parse", RUN_BRANCH, cwd=remote)
    assert finish["pull_request"] == {
        "id": pull_request.id,
        "number": pull_request.number,
        "url": pull_request.url,
    }
    # TD-527-3.
    assert [
        line["count"]
        for line in job_lines(tmp_path)
        if (line["line"], line.get("kind")) == ("finish", "pull_request")
    ] == [1, 1]
    record = run_end(tmp_path)
    # FR-429-2.
    assert record["outcome"] == "updated_pr"
    assert record["pull_request"] == pull_request.url
    assert record["reason"] is None
    assert record["github_changes"] == finish["changes"]
    assert record["github_changes"] != []
    # TR-524-1.
    assert list((tmp_path / "copies").iterdir()) == []


@pytest.mark.parametrize("state", ["CLOSED", "MERGED"])
def test_continuation_ends_when_the_pr_isnt_open_just_before_the_push(
    shared_setups: SharedSetups, tmp_path: Path, state: str
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    [opened] = github.pull_requests
    before = (
        run_git("rev-parse", RUN_BRANCH, cwd=remote),
        opened.body,
        list(github.comments[opened.id]),
    )
    ask_for_a_fix(tmp_path, FIRST_FIX)

    def closes(_: Path) -> None:
        opened.state = state

    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}, closes))

    with pytest.raises(RunEndedError) as ended:
        continue_run(recording(github, roles, remote, tmp_path))

    # FR-744-20.
    assert "isn't open" in str(ended.value)
    record = run_end(tmp_path)
    # FR-429-2.
    assert record["outcome"] == "ended_before_pr_update"
    # FR-744-20: nothing goes on the PR.
    assert before == (
        run_git("rev-parse", RUN_BRANCH, cwd=remote),
        opened.body,
        github.comments[opened.id],
    )
    assert handed_back(tmp_path, "pull_request", FIRST_ID) == []


def test_description_has_the_implementers_last_result(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_settings(author, SETTINGS)
    github = fake_github()
    issue_decline = "The issue asks for 6 tiles a player."
    fix_decline = "The rules want blue tiles."
    whole_run = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([finding("important", "The deal is short.")]),
            doc_reviewer_turn(),
            implementer_turn({}, "Decline", declined=[("R1-1", issue_decline)]),
            fix_validator_turn({"R1-1": None}),
        ]
    )
    start_run(run_services(github, whole_run, remote, tmp_path))
    ask_for_a_fix(tmp_path, FIRST_FIX)
    first = with_fields(
        answer_turn({"TILES.md": "6 or 7 tiles\n"}), {"summary": "Deals 6 or 7 tiles."}
    )
    last = with_fields(
        gives_reasons(
            answer_turn({"TILES.md": "7 tiles\n", "ruff.toml": "line-length = 120\n"}),
            {"ruff.toml": RUFF_REASON},
        ),
        {
            "summary": "Adds the tiles, and deals 7.",
            "declined": [{"finding_id": FIRST_ID, "reason": fix_decline}],
        },
    )
    roles = ScriptedQuery(
        [
            first,
            fix_validator_turn({FIRST_ID: STILL_SIX}),
            last,
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    continue_run(recording(github, roles, remote, tmp_path))

    [opened] = github.pull_requests
    # FR-744-4: the whole description, as for a PR the run opens.
    assert opened.body.startswith(f"Closes #{ISSUE_NUMBER}\n")
    assert "Adds the tiles, and deals 7." in opened.body
    assert "Deals 6 or 7 tiles." not in opened.body
    assert PR_HEADING in opened.body
    assert RUFF_REASON in opened.body
    assert FACTORY_VERSION in opened.body
    assert RUN_FOLDER in opened.body
    # FR-18: a finding of the round stays there. A fix request isn't a finding.
    assert issue_decline in opened.body
    assert fix_decline not in opened.body
    assert FIRST_ID not in opened.body


def test_failed_request_after_the_push_doesnt_stop_the_others(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    [opened] = github.pull_requests
    ask_for_a_fix(tmp_path, FIRST_FIX)
    answer = with_fields(
        answer_turn({"TILES.md": "7 tiles\n"}), {"summary": "Deals 7 tiles."}
    )
    github.broken.add("AddComment")

    with pytest.raises(OpenedPullRequestError) as ended:
        continue_run(recording(github, accepted_answer(answer), remote, tmp_path))

    record = run_end(tmp_path)
    # FR-160.
    assert ended.value.pull_request.url == record["pull_request"]
    # FR-429-2.
    assert record["outcome"] == "updated_pr"
    changes = record["github_changes"]
    assert isinstance(changes, list)
    got_through = [isinstance(c, dict) and c["got_through"] for c in changes]
    assert got_through.count(False) == 1
    # FR-744-4, FR-744-6.
    assert "Deals 7 tiles." in opened.body
    assert board_status(github) == "In review"
    # TD-527-1.
    [finish] = handed_back(tmp_path, "pull_request", FIRST_ID)
    assert finish["changes"] == changes
    # TR-524-1.
    assert list((tmp_path / "copies").iterdir()) == []


def test_resume_after_the_newest_fix_request_is_done_changes_nothing_on_the_pr(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    [opened] = github.pull_requests
    ask_for_a_fix(tmp_path, FIRST_FIX)
    answered = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))
    github.broken.add("AddComment")
    with pytest.raises(OpenedPullRequestError):
        continue_run(recording(github, answered, remote, tmp_path))
    github.broken.clear()
    changes = run_end(tmp_path)["github_changes"]
    # A machine that stops just after the job's finish leaves no record of the end.
    (tmp_path / RUN_END).unlink()
    opened.body = "Edited since.\n"
    comments = list(github.comments[opened.id])
    roles = ScriptedQuery([])

    pull_request = continue_run(recording(github, roles, remote, tmp_path))

    # FR-381-2.
    assert roles.calls == []
    assert opened.body == "Edited since.\n"
    assert github.comments[opened.id] == comments
    record = run_end(tmp_path)
    # FR-429-2.
    assert record["outcome"] == "updated_pr"
    assert record["pull_request"] == pull_request.url
    assert record["github_changes"] == changes
