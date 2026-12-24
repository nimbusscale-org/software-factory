import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from software_factory.github import wait_for_merge as command
from software_factory.github.fake_github import (
    REPO,
    FakeCheck,
    FakeGitHub,
    FakePullRequest,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from pydantic import JsonValue

    from software_factory.github.conftest import SetWaitingScript

NUMBER = 39

MINUTE = 60.0

LIMIT_MINUTES = 45

LIMIT = LIMIT_MINUTES * MINUTE

# Long past the limit, so a command that never ends fails the test rather than hanging
# it.
LONGEST_WAIT = 3 * LIMIT


class NeverEndedError(BaseException):
    """Raised from the pause, past any `except Exception` in the command."""


@pytest.fixture(autouse=True)
def time_limit(set_waiting_script: SetWaitingScript) -> None:
    set_waiting_script(time_limit_minutes=LIMIT_MINUTES)


@dataclass
class Clock:
    """A clock that moves on only when a test has time pass. It doesn't start at 0, as
    the machine's own clock doesn't."""

    started: float = 5000.0
    passed: float = 0.0

    def read(self) -> float:
        return self.started + self.passed


def open_pull_request(
    *, in_merge_queue: bool, conclusion: str | None
) -> FakePullRequest:
    """An open PR with one check. Its auto-merge is off, so nothing adds it to the merge
    queue."""
    return FakePullRequest(
        number=NUMBER,
        base="main",
        head="factory/issue-7-20261208-120000",
        title="Deal the tiles",
        body="Deals the tiles.",
        checks_passed=conclusion == "SUCCESS",
        in_merge_queue=in_merge_queue,
        checks=[FakeCheck(name="make-check", conclusion=conclusion)],
    )


def run_command(
    monkeypatch: pytest.MonkeyPatch,
    pull_request: FakePullRequest,
    step: Callable[[float], None] = lambda _: None,
    look_seconds: float = 0.0,
) -> float:
    """Runs the command on the PR until it ends, and hands back the seconds it ran for.

    `step` gets the seconds passed so far at each pause, and can change the PR. Each
    request to GitHub takes `look_seconds`.
    """
    clock = Clock()
    github = FakeGitHub(requires_merge_queue=True, pull_requests=[pull_request])

    async def graphql(query: str, variables: Mapping[str, JsonValue], /) -> JsonValue:
        clock.passed += look_seconds
        return await github(query, variables)

    async def sleep() -> None:
        clock.passed += MINUTE
        if clock.passed > LONGEST_WAIT:
            raise NeverEndedError
        step(clock.passed)

    monkeypatch.setattr(command, "gh_graphql", graphql)
    monkeypatch.setattr(command, "sleep", sleep)
    monkeypatch.setattr(command, "read_clock", clock.read)
    monkeypatch.setattr(sys, "argv", ["wait-for-merge", str(REPO), str(NUMBER)])
    command.main()
    return clock.passed


@pytest.mark.parametrize(
    ("in_merge_queue", "conclusion"),
    [
        pytest.param(False, "SUCCESS", id="never-queued"),
        pytest.param(True, "SUCCESS", id="stuck-in-the-merge-queue"),
        pytest.param(False, None, id="check-never-ends"),
    ],
)
def test_the_command_ends_at_its_time_limit_on_a_stuck_pr(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    in_merge_queue: bool,
    conclusion: str | None,
) -> None:
    pull_request = open_pull_request(
        in_merge_queue=in_merge_queue, conclusion=conclusion
    )

    # A nonzero exit status would raise SystemExit here.
    ran_for = run_command(monkeypatch, pull_request)

    # TR-688-1.
    assert capsys.readouterr().out.splitlines()[-1] == "ran out of time"
    assert ran_for == LIMIT


def test_a_change_to_the_pr_doesnt_start_the_time_limit_again(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pull_request = open_pull_request(in_merge_queue=False, conclusion=None)

    def pass_the_check_partway(passed: float) -> None:
        if passed >= LIMIT - 20 * MINUTE:
            pull_request.checks[0].conclusion = "SUCCESS"
            pull_request.checks_passed = True

    ran_for = run_command(monkeypatch, pull_request, pass_the_check_partway)

    # TR-688-1.
    assert capsys.readouterr().out.splitlines()[-1] == "ran out of time"
    assert ran_for == LIMIT


def test_the_time_limit_counts_the_time_the_looks_take(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pull_request = open_pull_request(in_merge_queue=True, conclusion="SUCCESS")

    ran_for = run_command(monkeypatch, pull_request, look_seconds=MINUTE)

    # TR-688-1: the limit is on the time the script has run, not on its pauses. It can
    # pass the limit by the one pause and look under way.
    assert capsys.readouterr().out.splitlines()[-1] == "ran out of time"
    assert LIMIT <= ran_for <= LIMIT + 2 * MINUTE


def test_the_command_doesnt_end_early_on_a_pr_that_merges(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pull_request = open_pull_request(in_merge_queue=True, conclusion="SUCCESS")

    def merge_just_before_the_limit(passed: float) -> None:
        if passed >= LIMIT - MINUTE:
            pull_request.in_merge_queue = False
            pull_request.state = "MERGED"

    ran_for = run_command(monkeypatch, pull_request, merge_just_before_the_limit)

    # TR-688-1, TR-607-1, TR-607-5.
    assert capsys.readouterr().out.splitlines()[-1] == "merged"
    assert ran_for == LIMIT - MINUTE
