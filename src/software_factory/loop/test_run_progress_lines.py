"""Tests of the lines a run prints as its jobs start and end, of the time zone of its
times, and of where its progress is kept."""

import re
from typing import TYPE_CHECKING

import pytest

from software_factory.github.fake_github import REPO
from software_factory.loop import command
from software_factory.loop.admission import RunRefusedError
from software_factory.loop.conftest import push_settings
from software_factory.loop.run import RunEndedError
from software_factory.loop.settings import SettingsError, project_settings
from software_factory.loop.test_run_progress_comment import (
    DASH,
    NEW_YORK,
    THE_ISSUES_WORK,
    job_lines,
    lines_of,
    passing_roles,
    progress_github,
    progress_services,
    run_to_its_end,
    takes,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.pull_request import PullRequest
    from software_factory.loop.run import RunRequest, Services


def test_refused_run_posts_no_progress_comment(
    author: Path, remote: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    push_settings(author, "turn_cap = 2\n")
    github = progress_github()

    with pytest.raises(RunRefusedError):
        run_to_its_end(progress_services(github, ScriptedQuery([]), remote, tmp_path))

    # FR-745-1.
    assert github.bodies == {}
    printed = capsys.readouterr().out.splitlines()
    # FR-745-7: the admission phase's start and its end.
    assert len([line for line in printed if "Admission phase" in line]) == 2


def test_command_keeps_the_progress_in_the_run_folder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[Path | None] = []

    async def fake_run(_request: RunRequest, services: Services) -> PullRequest:
        seen.append(services.progress)
        message = "No result."
        raise RunEndedError(message)

    for name in ("GH_TOKEN", "FACTORY_VERSION", "FACTORY_RUN_FOLDER"):
        monkeypatch.setenv(name, "set")
    monkeypatch.setattr(command, "run", fake_run)
    monkeypatch.setattr("sys.argv", ["run", str(REPO), "7"])

    with pytest.raises(SystemExit):
        command.main()

    # FR-745-5: a resume reads the comment's ID and the jobs from the run folder.
    assert seen == [command.RUN_FOLDER / "progress.json"]


def test_times_are_in_the_time_zone_the_settings_give(
    author: Path, remote: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    push_settings(author, 'time_zone = "Europe/Madrid"\n')
    github = progress_github()
    roles = passing_roles(github.clock)
    roles.turns[0] = takes(roles.turns[0], github.clock, 66)

    run_to_its_end(progress_services(github, roles, remote, tmp_path))

    comment = github.progress()
    [work] = lines_of(comment, THE_ISSUES_WORK)
    # FR-745-8, FR-745-2: a time on a later day than the run's start gives its date.
    assert work == (f"- **{THE_ISSUES_WORK}:** 10:33 PM {DASH} Nov 25, 12:13 AM. Done.")
    assert "Run started Nov 24, 2026, 10:30 PM CET" in comment
    printed = capsys.readouterr().out.splitlines()
    [started, ended] = [line for line in printed if THE_ISSUES_WORK in line]
    # FR-745-7, FR-745-8.
    assert "started" in started
    assert "10:33 PM" in started
    assert "ended" in ended
    assert "12:13 AM" in ended


def test_time_zone_that_isnt_one_isnt_valid() -> None:
    # FR-745-8.
    assert project_settings(NEW_YORK).time_zone == "America/New_York"
    # FR-26.
    with pytest.raises(SettingsError, match="time_zone"):
        project_settings('time_zone = "Mars/Olympus_Mons"\n')


def test_run_prints_a_line_as_each_listed_job_starts_and_ends(
    author: Path, remote: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    push_settings(author, NEW_YORK)
    github = progress_github()
    roles = passing_roles(github.clock)

    run_to_its_end(progress_services(github, roles, remote, tmp_path))

    printed = capsys.readouterr().out.splitlines()
    names = [
        line.removeprefix("- **").split(":**")[0]
        for line in job_lines(github.progress())
    ]
    assert len(names) == 6
    for name in names:
        [started, ended] = [line for line in printed if name in line]
        # FR-745-7.
        assert "started" in started
        assert "ended" in ended
        assert re.search(r"\d:\d\d [AP]M", started)
        assert re.search(r"\d:\d\d [AP]M", ended)
