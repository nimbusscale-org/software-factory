"""Tests of how a run's progress is kept, printed and sent to GitHub."""

import asyncio
import os
import sys
from dataclasses import dataclass, field, replace
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from software_factory.config import factory_config
from software_factory.github.api import GitHubError
from software_factory.github.fake_github import REPO
from software_factory.loop.admission import RunRefusedError
from software_factory.loop.conftest import ISSUE_NUMBER, STARTED
from software_factory.loop.job_list import JobList
from software_factory.loop.progress import Progress, new_progress, resumed_progress
from software_factory.loop.run import RunRequest, how_it_ended, run
from software_factory.loop.settings import project_settings
from software_factory.loop.test_run_progress_comment import (
    THE_ISSUES_WORK,
    passing_roles,
    progress_github,
    progress_services,
    run_to_its_end,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery, Timing

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue


@dataclass
class LosesReply:
    """A GitHub that posts each comment, and whose reply to the first post is lost."""

    # Whether the lost reply never comes, in place of an error.
    hangs: bool = False
    comments: dict[str, str] = field(default_factory=lambda: {"IC_0": "Hello."})

    async def __call__(
        self, query: str, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        if "ReadLastComments" in query:
            nodes: list[JsonValue] = [
                {"id": key, "body": body} for key, body in self.comments.items()
            ]
            return {"data": {"node": {"comments": {"nodes": nodes}}}}
        if "UpdateComment" in query:
            comment = str(variables["id"])
            self.comments[comment] = str(variables["body"])
            return {"data": {"updateIssueComment": {"issueComment": {"id": comment}}}}
        comment = f"IC_{len(self.comments)}"
        self.comments[comment] = str(variables["body"])
        if self.hangs:
            await asyncio.Event().wait()
        message = "The connection dropped."
        raise GitHubError(message)


@pytest.mark.parametrize("hangs", [False, True])
def test_comment_whose_reply_was_lost_isnt_posted_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, hangs: bool
) -> None:
    limits = factory_config().progress_comment
    monkeypatch.setitem(vars(limits), "request_time_limit_seconds", 0.05)
    github = LosesReply(hangs=hangs)
    path = tmp_path / "progress.json"

    async def one_job() -> None:
        progress = Progress(github, lambda: STARTED, path, new_progress(STARTED))
        progress.admitted("I_7", "America/New_York")
        with progress.job("Check step") as end:
            await asyncio.sleep(0.01)
            end("Passed.")
        await progress.run_ended("The end.")

    asyncio.run(one_job())

    # TR-745-4.
    assert list(github.comments) == ["IC_0", "IC_1"]
    assert github.comments["IC_0"] == "Hello."
    assert github.comments["IC_1"].startswith("The end.")


def test_run_stopped_with_ctrl_c_says_so(remote: Path, tmp_path: Path) -> None:
    github = progress_github()
    goes = asyncio.Event()
    github.shown[f"**Now:** {THE_ISSUES_WORK}"] = goes
    roles = passing_roles(github.clock)
    roles.turns[0] = replace(roles.turns[0], timing=Timing(hangs=True))
    request = RunRequest(repo=REPO, issue_number=ISSUE_NUMBER, started_at=STARTED)

    async def interrupted() -> None:
        going = asyncio.create_task(
            run(request, progress_services(github, roles, remote, tmp_path))
        )
        await goes.wait()
        going.cancel()
        await going

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(interrupted())

    comment = github.progress()
    # FR-745-12.
    assert comment.startswith("**Run stopped")
    assert "**Now:**" not in comment
    # FR-745-10.
    assert "Stopped." in comment.splitlines()[-3]


def test_run_whose_admission_cant_be_recorded_counts_as_refused(
    remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*_: object) -> None:
        message = "No space left on device"
        raise OSError(message)

    monkeypatch.setattr(JobList, "finished", full)
    github = progress_github()
    run_end = tmp_path / "run-end.json"
    services = progress_services(github, ScriptedQuery([]), remote, tmp_path)

    with pytest.raises(OSError, match="No space"):
        run_to_its_end(replace(services, run_end=run_end))

    # FR-429-2.
    assert '"outcome":"refused"' in run_end.read_text()
    # FR-745-1.
    assert github.on_issue() == []


def test_refusal_gives_the_first_line_of_its_reason() -> None:
    how = how_it_ended(RunRefusedError("One.\n\nTwo."))

    # FR-745-4.
    assert how == "**Run ended without a PR:** One."


def test_job_goes_on_when_its_lines_cant_be_printed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reader, writer = os.pipe()
    os.close(reader)
    progress = Progress(LosesReply(), lambda: STARTED, None, new_progress(STARTED))
    broken = os.fdopen(writer, "w")
    monkeypatch.setattr(sys, "stdout", broken)

    with progress.job("Check step") as end:
        end("Passed.")

    # TR-745-3.
    assert progress.kept.jobs[0].ended == "Passed."
    with pytest.raises(BrokenPipeError):
        broken.close()


def test_progress_file_with_no_real_time_zone_counts_as_unreadable(
    tmp_path: Path,
) -> None:
    path = tmp_path / "progress.json"
    kept = new_progress(STARTED).model_dump_json()
    path.write_text(kept.replace("America/New_York", "Mars/X"))

    # TR-745-2, TR-14.
    assert resumed_progress(path, STARTED).time_zone == "America/New_York"


def test_time_gives_its_date_when_the_runs_start_isnt_known() -> None:
    resumed_at = STARTED + timedelta(days=1)
    kept = resumed_progress(None, resumed_at)
    progress = Progress(LosesReply(), lambda: resumed_at, None, kept)

    # FR-745-11.
    assert progress.time(resumed_at) == "Nov 25, 4:30 PM"


@pytest.mark.parametrize("name", ["US/Eastern", "Asia/Calcutta", "Europe/Kiev", "EST"])
def test_older_name_of_a_time_zone_is_valid(name: str) -> None:
    # Bug: a time zone's older name was refused where the machine's own time zone files
    # leave the older names out.
    assert project_settings(f'time_zone = "{name}"\n').time_zone == name


def test_an_older_update_never_overwrites_a_newer_one(tmp_path: Path) -> None:
    going, most_at_once = 0, 0
    bodies: list[str] = []

    async def slow_github(_: str, variables: Mapping[str, JsonValue]) -> JsonValue:
        nonlocal going, most_at_once
        going += 1
        most_at_once = max(most_at_once, going)
        await asyncio.sleep(0.01)
        going -= 1
        bodies.append(str(variables["body"]))
        node: JsonValue = {"id": "IC_1"}
        return {
            "data": {
                "addComment": {"commentEdge": {"node": node}},
                "updateIssueComment": {"issueComment": node},
            }
        }

    async def many_changes() -> None:
        progress = Progress(
            slow_github,
            lambda: STARTED,
            tmp_path / "progress.json",
            new_progress(STARTED),
        )
        progress.admitted("I_7", "America/New_York")
        for number in range(5):
            with progress.job(f"Job {number}") as end:
                await asyncio.sleep(0.003)
                end("Done.")
        await progress.run_ended("The end.")

    asyncio.run(many_changes())

    # FR-745-3: each update waits for the one before it, so the comment ends up with
    # the newest progress.
    assert most_at_once == 1
    assert bodies[-1].startswith("The end.")
    assert "Job 4" in bodies[-1]
