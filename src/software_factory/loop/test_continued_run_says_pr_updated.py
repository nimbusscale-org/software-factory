"""Tests of where a continuation says that it brought the run's PR up to date: the run's
progress comment, and what the command prints."""

import sys
from typing import TYPE_CHECKING

import pytest

from software_factory.github.fake_github import REPO
from software_factory.loop import command
from software_factory.loop.conftest import (
    FACTORY_VERSION,
    ISSUE_NUMBER,
    RUN_FOLDER,
)
from software_factory.loop.run import RunRequest, run
from software_factory.loop.test_continued_run import (
    FIRST_FIX,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    finished_run,
    finished_run_with_progress,
    run_services,
)
from software_factory.loop.test_continued_run_updates_pr import (
    continue_run,
    recording,
    run_end,
)
from software_factory.loop.test_run_progress_comment import ProgressGitHub

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from software_factory.github.pull_request import PullRequest
    from software_factory.loop.run import Services
    from software_factory.loop.shared_setups import SharedSetups


def test_progress_comment_ends_with_the_pr_brought_up_to_date(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run_with_progress, tmp_path)
    assert isinstance(github, ProgressGitHub)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    pull_request = continue_run(run_services(github, roles, remote, tmp_path))

    lines = github.progress().splitlines()
    # FR-745-4.
    assert f"**Run brought its PR up to date:** {pull_request.url}" in lines
    assert "opened its PR" not in github.progress()


@pytest.fixture
def run_command(monkeypatch: pytest.MonkeyPatch) -> Callable[[Services], None]:
    """Resumes the run with the command, with the services it's given in place of the
    ones the command makes."""

    def main(services: Services) -> None:
        async def run_with_fakes(request: RunRequest, _: Services) -> PullRequest:
            return await run(request, services)

        monkeypatch.setattr(command, "run", run_with_fakes)
        monkeypatch.setenv("GH_TOKEN", "token-for-github")
        monkeypatch.setenv("FACTORY_VERSION", FACTORY_VERSION)
        monkeypatch.setenv("FACTORY_RUN_FOLDER", RUN_FOLDER)
        arguments = ["run", "--resume", str(REPO), str(ISSUE_NUMBER)]
        monkeypatch.setattr(sys, "argv", arguments)
        command.main()

    return main


@pytest.fixture
def finished(shared_setups: SharedSetups, tmp_path: Path) -> Services:
    """The services of a continuation of a finished run, whose answer is accepted."""
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))
    return recording(github, roles, remote, tmp_path)


def test_command_says_the_run_brought_its_pr_up_to_date(
    finished: Services,
    tmp_path: Path,
    run_command: Callable[[Services], None],
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_command(finished)

    printed = capsys.readouterr().out
    # FR-160.
    assert str(run_end(tmp_path)["pull_request"]) in printed
    # FR-744-15: the continuation opened no PR.
    assert "brought its PR up to date" in printed
    assert "opened its PR" not in printed
