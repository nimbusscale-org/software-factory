"""Test that the waiting script applies each of its settings in the factory's config,
whatever its value."""

import asyncio
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

import software_factory
from software_factory.github import wait_for_merge as command
from software_factory.github.api import GitHubError
from software_factory.github.fake_github import (
    REPO,
    FakeCheck,
    FakeGitHub,
    FakePullRequest,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue

SHIPPED = Path(software_factory.__file__).with_name("factory.toml")

NUMBER = 39

REFUSAL = "A request to GitHub failed: gh: HTTP 502"

# When the fake GitHub says each check that has a conclusion finished.
CHECKS_FINISHED = datetime(2026, 12, 8, 11, 45, tzinfo=UTC)

# The time that passes at each pause between looks. No other time passes.
PAUSE = 30.0

# More looks than any of these tests needs, so a command that never ends fails the
# test rather than hanging it.
MOST_PAUSES = 40

# A value for each setting. Each test changes the one it's about. The time limits here
# are longer than any test runs for.
VALUES: dict[str, float] = {
    "time_limit_minutes": 1000,
    "request_time_limit_seconds": 1000,
    "failed_look_limit": 3,
    "merge_queue_wait_minutes": 1000,
    "retry_limit": 2,
}

type Apply = Callable[[str, float], None]


class NeverEndedError(BaseException):
    """Raised from the pause, past any `except Exception` in the command."""


def set_line(text: str, key: str, value: float) -> str:
    changed, count = re.subn(
        rf"^(\[waiting_script\]\n(?:[^\[].*\n|\n)*?{key} = ).*$",
        rf"\g<1>{value}",
        text,
        flags=re.MULTILINE,
    )
    assert count == 1, f"[waiting_script] doesn't set {key} on one line."
    return changed


@pytest.fixture
def apply(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Apply:
    """Points the factory at a copy of its config that has VALUES, with one setting
    changed. A test that calls it for two values also shows that the script reads the
    setting when it runs, not when its module is imported."""

    def apply_setting(key: str, value: float) -> None:
        text = SHIPPED.read_text(encoding="utf-8")
        for name, number in {**VALUES, key: value}.items():
            text = set_line(text, name, number)
        config = tmp_path / f"{key}-{value}.toml"
        config.write_text(text, encoding="utf-8")
        monkeypatch.setattr("software_factory.config.CONFIG_FILE", config)

    return apply_setting


@dataclass
class Wait:
    """One start of the waiting script on a PR in the fake GitHub."""

    pull_request: FakePullRequest
    requires_merge_queue: bool = True
    # Moves the PR on at each pause, as time passing would.
    step: Callable[[], None] = lambda: None
    # The reads of the PR that GitHub refuses, counted from 1.
    refused_reads: set[int] = field(default_factory=set)
    # The kind of request that takes a while, or None when every request is quick. A
    # slow read is one after the first look.
    slow: str | None = None
    # The seconds the script has run for.
    passed: float = 0.0
    reads: int = 0
    pauses: int = 0
    # The slow requests that were stopped before they ended.
    stopped: int = 0
    # The seconds passed at each request that adds the PR to the merge queue.
    added_at: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.github = FakeGitHub(
            requires_merge_queue=self.requires_merge_queue,
            pull_requests=[self.pull_request],
        )

    async def graphql(
        self, query: str, variables: Mapping[str, JsonValue], /
    ) -> JsonValue:
        if "ReadPullRequestToWaitFor" in query:
            self.reads += 1
            if self.reads in self.refused_reads:
                raise GitHubError(REFUSAL)
            if self.slow == "read" and self.reads > 1:
                await self.take_a_while()
        if "EnqueuePullRequest" in query:
            self.added_at.append(self.passed)
        return await self.github(query, variables)

    async def post(self, path: str, /) -> JsonValue:
        if self.slow == "rerun":
            await self.take_a_while()
        return await self.github.post(path)

    async def take_a_while(self) -> None:
        try:
            await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            self.stopped += 1
            raise

    async def sleep(self) -> None:
        self.passed += PAUSE
        self.pauses += 1
        if self.pauses > MOST_PAUSES:
            raise NeverEndedError
        self.step()

    def run(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Runs the command. It raises SystemExit when the exit status isn't 0."""
        # The clock doesn't start at 0, as the machine's own clock doesn't.
        monkeypatch.setattr(command, "read_clock", lambda: 5000.0 + self.passed)
        monkeypatch.setattr(
            command,
            "read_wall_clock",
            lambda: CHECKS_FINISHED + timedelta(seconds=self.passed),
        )
        monkeypatch.setattr(command, "sleep", self.sleep)
        monkeypatch.setattr(command, "gh_graphql", self.graphql)
        monkeypatch.setattr(command, "gh_rest_post", self.post)
        monkeypatch.setattr(sys, "argv", ["wait-for-merge", str(REPO), str(NUMBER)])
        command.main()


def open_pull_request(
    *conclusions: str, in_merge_queue: bool = False
) -> FakePullRequest:
    """An open PR with a check for each conclusion, named check-0, check-1 and so on."""
    return FakePullRequest(
        number=NUMBER,
        base="main",
        head="factory/issue-7-20261208-120000",
        title="Deal the tiles",
        body="Deals the tiles.",
        checks_passed=set(conclusions) == {"SUCCESS"},
        in_merge_queue=in_merge_queue,
        checks=[
            FakeCheck(name=f"check-{index}", conclusion=conclusion)
            for index, conclusion in enumerate(conclusions)
        ],
        timeline=[{"__typename": "AddedToMergeQueueEvent"}] if in_merge_queue else [],
    )


def merge(pull_request: FakePullRequest) -> None:
    pull_request.in_merge_queue = False
    pull_request.state = "MERGED"


def last_line(capsys: pytest.CaptureFixture[str]) -> str:
    return capsys.readouterr().out.splitlines()[-1]


def test_the_script_runs_out_of_time_at_its_time_limit(
    apply: Apply, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for minutes in (2, 4.5):
        apply("time_limit_minutes", minutes)
        wait = Wait(open_pull_request("SUCCESS", in_merge_queue=True))

        wait.run(monkeypatch)

        # TR-688-1: an exit status other than 0 would raise SystemExit above.
        assert last_line(capsys) == "ran out of time"
        assert wait.passed == minutes * 60


@pytest.mark.parametrize("slow", ["read", "rerun"])
def test_a_request_is_stopped_only_past_the_request_time_limit(
    apply: Apply,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    slow: str,
) -> None:
    def slow_wait() -> Wait:
        """A wait that ends once its slow request has gone through."""
        if slow == "read":
            queued = open_pull_request("SUCCESS", in_merge_queue=True)
            return Wait(queued, step=lambda: merge(queued), slow=slow)
        failed = open_pull_request("FAILURE")

        def pass_the_rerun() -> None:
            if failed.checks[0].reruns:
                failed.checks[0].conclusion = "SUCCESS"

        return Wait(failed, requires_merge_queue=False, step=pass_the_rerun, slow=slow)

    apply("request_time_limit_seconds", 0.05)
    too_slow = slow_wait()
    with pytest.raises(SystemExit) as error:
        too_slow.run(monkeypatch)

    # TR-688-2: each stopped request counts as failed, so the script sends it again
    # until its failed look limit.
    assert too_slow.stopped == VALUES["failed_look_limit"]
    assert error.value.code

    apply("request_time_limit_seconds", 300)
    in_time = slow_wait()
    in_time.run(monkeypatch)

    # TR-688-2: a request that ends within the limit isn't stopped.
    assert in_time.stopped == 0
    assert last_line(capsys) == ("merged" if slow == "read" else "checks passed")


def test_the_script_ends_with_the_error_at_its_failed_look_limit(
    apply: Apply, monkeypatch: pytest.MonkeyPatch
) -> None:
    for limit in (2, 5):
        apply("failed_look_limit", limit)
        wait = Wait(
            open_pull_request("SUCCESS", in_merge_queue=True),
            refused_reads=set(range(2, MOST_PAUSES)),
        )

        with pytest.raises(SystemExit) as error:
            wait.run(monkeypatch)

        # TR-607-4: the first look, then as many failed ones as the limit.
        assert wait.reads == 1 + limit
        assert error.value.code == REFUSAL


def test_only_failed_looks_in_a_row_count_toward_the_failed_look_limit(
    apply: Apply, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for limit in (2, 5):
        apply("failed_look_limit", limit)
        # One fewer failed look than the limit, on each side of a good one.
        good = limit + 1
        last = 2 * limit + 1
        pull_request = open_pull_request("SUCCESS", in_merge_queue=True)
        wait = Wait(pull_request, refused_reads=set(range(2, last)) - {good})

        def merge_before_the_last_look(wait: Wait = wait, last: int = last) -> None:
            if wait.reads == last - 1:
                merge(wait.pull_request)

        wait.step = merge_before_the_last_look
        wait.run(monkeypatch)

        # TR-607-4.
        assert last_line(capsys) == "merged"
        assert wait.reads == last


def test_a_pr_left_out_of_the_merge_queue_is_added_after_the_merge_queue_wait(
    apply: Apply, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for minutes in (3, 8.5):
        apply("merge_queue_wait_minutes", minutes)
        pull_request = open_pull_request("SUCCESS")
        pull_request.auto_merge = True

        def merge_once_queued(pull_request: FakePullRequest = pull_request) -> None:
            if pull_request.in_merge_queue:
                merge(pull_request)

        wait = Wait(pull_request, step=merge_once_queued)
        wait.run(monkeypatch)

        # TR-687-1: the check finished as the script started.
        assert wait.added_at == [minutes * 60]
        assert last_line(capsys) == "merged"


@pytest.mark.parametrize("requires_merge_queue", [True, False])
def test_a_failed_check_runs_again_up_to_the_retry_limit(
    apply: Apply,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    requires_merge_queue: bool,
) -> None:
    for limit in (0, 1, 3):
        apply("retry_limit", limit)
        pull_request = open_pull_request("FAILURE")
        check = pull_request.checks[0]

        def fail_the_rerun(check: FakeCheck = check) -> None:
            check.conclusion = "FAILURE"

        Wait(pull_request, requires_merge_queue, step=fail_the_rerun).run(monkeypatch)

        # TR-607-2.
        assert check.reruns == limit
        assert last_line(capsys) == "check failed: check-0"


def test_a_pr_removed_for_a_failed_check_is_queued_again_up_to_the_retry_limit(
    apply: Apply, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for limit in (0, 1, 3):
        apply("retry_limit", limit)
        pull_request = open_pull_request("SUCCESS", in_merge_queue=True)

        def remove(pull_request: FakePullRequest = pull_request) -> None:
            if pull_request.in_merge_queue:
                pull_request.in_merge_queue = False
                pull_request.timeline.append(
                    {
                        "__typename": "RemovedFromMergeQueueEvent",
                        "reason": "failed_checks",
                    }
                )

        wait = Wait(pull_request, step=remove)
        wait.run(monkeypatch)

        # TR-607-2.
        assert wait.github.mutations.count("EnablePullRequestAutoMerge") == limit
        assert last_line(capsys).startswith("check failed")


def test_the_retry_limit_counts_the_tries_of_every_check_together(
    apply: Apply, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for limit in (1, 3):
        apply("retry_limit", limit)
        pull_request = open_pull_request("FAILURE", "SUCCESS")

        def pass_the_rerun_and_fail_the_other(
            checks: list[FakeCheck] = pull_request.checks,
        ) -> None:
            for check in checks:
                rerun = check.conclusion is None
                check.conclusion = "SUCCESS" if rerun else "FAILURE"

        wait = Wait(pull_request, step=pass_the_rerun_and_fail_the_other)
        wait.run(monkeypatch)

        # TR-607-2: the limit is on the tries in one start, not on each check's.
        assert sum(check.reruns for check in pull_request.checks) == limit
        assert last_line(capsys) == "check failed: check-1"
