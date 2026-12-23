import sys
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from software_factory.github.api import GitHubError, Repo
from software_factory.github.pull_request import OpenedPullRequestError, PullRequest
from software_factory.loop import command
from software_factory.loop.admission import RunRefusedError
from software_factory.loop.admission_phase import CopiesLeftError
from software_factory.loop.command import parse_request, role_runner
from software_factory.loop.run import (
    RunEndedError,
)
from software_factory.roles.agent_list import AgentListEntry

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

    from software_factory.loop.run import RunRequest, Services


@pytest.fixture(autouse=True)
def sfe_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The variables the SFE sets for the command."""
    monkeypatch.setenv("GH_TOKEN", "token-for-github")
    monkeypatch.setenv("FACTORY_VERSION", "0123456789ab")
    monkeypatch.setenv(
        "FACTORY_RUN_FOLDER", "20261124T213000Z-example-org-example-repo-7"
    )


def test_command_reads_the_repo_and_issue() -> None:
    before = datetime.now(UTC)

    request = parse_request(["example-org/example-repo", "7"])

    # FR-1.
    assert request.repo == Repo(owner="example-org", name="example-repo")
    assert request.issue_number == 7
    # FR-87: the time the run started, which names its run branch.
    assert before <= request.started_at <= datetime.now(UTC)


def test_command_refuses_a_repo_that_isnt_owner_and_name() -> None:
    # FR-1: a repo that isn't given as owner/name is refused.
    with pytest.raises(SystemExit):
        parse_request(["example-repo", "7"])


def pull_request() -> PullRequest:
    url = "https://github.com/example-org/example-repo/pull/100"
    return PullRequest(id="PR_100", number=100, url=url)


def fake_run(
    outcome: PullRequest | Exception,
) -> Callable[[RunRequest, Services], Awaitable[PullRequest]]:
    async def run(_request: RunRequest, _services: Services) -> PullRequest:
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return run


@pytest.mark.parametrize(
    "case",
    [
        (RunRefusedError("No issue."), "The run didn't start. No issue."),
        (RunEndedError("No result."), "The run ended without a PR. No result."),
        (
            OpenedPullRequestError(pull_request(), GitHubError("No comment."), []),
            (
                "The run opened its PR, https://github.com/example-org/example-repo/pull/100,"
                " and then: No comment."
            ),
        ),
    ],
)
def test_command_says_why_a_run_ended(
    monkeypatch: pytest.MonkeyPatch, case: tuple[Exception, str]
) -> None:
    error, message = case
    monkeypatch.setattr(command, "run", fake_run(error))
    monkeypatch.setattr(sys, "argv", ["run", "example-org/example-repo", "7"])

    with pytest.raises(SystemExit) as exited:
        command.main()

    # FR-122, FR-160.
    assert exited.value.code == message


def test_command_prints_the_pr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(command, "run", fake_run(pull_request()))
    monkeypatch.setattr(sys, "argv", ["run", "example-org/example-repo", "7"])

    command.main()

    # FR-160.
    assert capsys.readouterr().out == (
        "The run opened its PR: https://github.com/example-org/example-repo/pull/100\n"
    )


def test_command_prints_the_pr_when_the_working_copy_isnt_removed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    left = CopiesLeftError(pull_request(), OSError("Permission denied"))
    monkeypatch.setattr(command, "run", fake_run(left))
    monkeypatch.setattr(sys, "argv", ["run", "example-org/example-repo", "7"])

    command.main()

    # Bug: a working copy that couldn't be removed made a run that opened its PR say
    # the run didn't start.
    printed = capsys.readouterr()
    assert printed.out == (
        "The run opened its PR: https://github.com/example-org/example-repo/pull/100\n"
    )
    assert printed.err == "The run's copies weren't removed: Permission denied\n"


def test_command_says_why_a_run_ended_when_the_working_copy_isnt_removed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    left = CopiesLeftError(RunEndedError("No result."), OSError("Busy."))
    monkeypatch.setattr(command, "run", fake_run(left))
    monkeypatch.setattr(sys, "argv", ["run", "example-org/example-repo", "7"])

    with pytest.raises(SystemExit) as exited:
        command.main()

    # Bug: a working copy that couldn't be removed made a run that ended without a PR
    # say the run didn't start.
    assert exited.value.code == (
        "The run ended without a PR. No result.\n\n"
        "The run's copies weren't removed: Busy."
    )


def implementer_past_its_budget() -> AgentListEntry:
    return AgentListEntry(
        agent="implementer",
        resumed=False,
        session_id="session-before-the-stop",
        ended="success",
        error=None,
        turns=130,
        replies=120,
        turn_budget=100,
        cost_usd=4.5,
        duration_ms=600000,
        result=None,
    )


def test_resumed_run_keeps_the_starts_made_before_it_was_resumed(
    tmp_path: Path,
) -> None:
    agent_list = tmp_path / "agents.jsonl"
    before_the_stop = implementer_past_its_budget()
    # The last line is cut off, as a machine stop leaves it.
    agent_list.write_text(
        before_the_stop.model_dump_json() + "\n" + '{"agent": "quality-rev'
    )
    request = parse_request(["--resume", "example-org/example-repo", "7"])

    runner = role_runner(request, agent_list)

    # FR-528-3: the PR's comment lists each start that went past its turn budget,
    # including those made before the run was resumed.
    assert runner.starts == [before_the_stop]


def test_new_run_starts_with_no_starts(tmp_path: Path) -> None:
    agent_list = tmp_path / "agents.jsonl"
    agent_list.write_text(implementer_past_its_budget().model_dump_json() + "\n")
    request = parse_request(["example-org/example-repo", "7"])

    runner = role_runner(request, agent_list)

    # FR-528-3: a new run's comment lists only its own starts.
    assert runner.starts == []
