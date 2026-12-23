import asyncio
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from software_factory.github import wait_for_merge as command
from software_factory.github.fake_github import (
    REPO,
    FakeCheck,
    FakeGitHub,
    FakePullRequest,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    import pytest
    from pydantic import JsonValue

    from software_factory.github.conftest import SetWaitingScript

NUMBER = 39

STARTED = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)

# More looks than any of these tests needs, so a command that never ends fails the
# test rather than hanging it.
MOST_PAUSES = 40


class NeverEndedError(BaseException):
    """Raised from the pause, past any `except Exception` in the command."""


@dataclass
class LeavingOut:
    """The fake GitHub, which never adds the PR to the merge queue by itself.

    It gives GitHub's `autoMergeRequest` and `completedAt` with the PR, and answers
    `enqueuePullRequest`.
    """

    github: FakeGitHub
    # When each check finished, in minutes since the start, by the check's name.
    finished: dict[str, float]
    # The minutes since the start.
    now: int = 0
    # The minute of each `enqueuePullRequest` request.
    added_at: list[int] = field(default_factory=list)

    @property
    def pull_request(self) -> FakePullRequest:
        return self.github.pull_requests[0]

    def read_wall_clock(self) -> datetime:
        return STARTED + timedelta(minutes=self.now)

    async def __call__(
        self, query: str, variables: Mapping[str, JsonValue], /
    ) -> JsonValue:
        if "enqueuePullRequest" in query:
            return self.enqueue(variables)
        reply = await self.github(query, variables)
        if "ReadPullRequestToWaitFor" not in query:
            return reply
        return self.with_times_and_auto_merge(reply)

    async def post(self, path: str, /) -> JsonValue:
        return await self.github.post(path)

    def enqueue(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        assert variables["pullRequestId"] == self.pull_request.id
        self.added_at.append(self.now)
        self.pull_request.in_merge_queue = True
        self.pull_request.timeline.append({"__typename": "AddedToMergeQueueEvent"})
        return {"data": {"enqueuePullRequest": {"clientMutationId": None}}}

    def with_times_and_auto_merge(self, reply: JsonValue) -> JsonValue:
        changed = json.loads(json.dumps(reply))
        node = changed["data"]["repository"]["pullRequest"]
        node["autoMergeRequest"] = (
            {"enabledAt": "2026-12-08T11:40:00Z"}
            if self.pull_request.auto_merge
            else None
        )
        commit = node["commits"]["nodes"][0]["commit"]
        for check in commit["statusCheckRollup"]["contexts"]["nodes"]:
            check["completedAt"] = (
                None
                if check["conclusion"] is None
                else self.completed_at(check["name"])
            )
        result: JsonValue = changed
        return result

    def completed_at(self, name: str) -> str:
        completed = STARTED + timedelta(minutes=self.finished[name])
        return completed.strftime("%Y-%m-%dT%H:%M:%SZ")


def left_out(*, auto_merge: bool, checks: dict[str, float]) -> LeavingOut:
    """A PR that isn't in the merge queue, though its base branch requires it. `checks`
    gives the minute each of its checks finished."""
    pull_request = FakePullRequest(
        number=NUMBER,
        base="main",
        head="factory/issue-7-20261208-120000",
        title="Deal the tiles",
        body="Deals the tiles.",
        checks_passed=True,
        auto_merge=auto_merge,
        checks=[FakeCheck(name=name, conclusion="SUCCESS") for name in checks],
        # GitHub keeps this event in the timeline after auto-merge is turned off.
        timeline=[{"__typename": "AutoMergeEnabledEvent"}],
    )
    github = FakeGitHub(requires_merge_queue=True, pull_requests=[pull_request])
    return LeavingOut(github, finished=dict(checks))


def wait(
    monkeypatch: pytest.MonkeyPatch, api: LeavingOut, step: Callable[[], None]
) -> str:
    """Runs the command on the PR, and hands back the last line it prints.

    A minute passes at each pause, and then `step` moves the PR on.
    """

    async def pause() -> None:
        api.now += 1
        if api.now > MOST_PAUSES:
            raise NeverEndedError
        step()

    monkeypatch.setattr(command, "read_wall_clock", api.read_wall_clock)
    return asyncio.run(command.wait_for_merge(api, REPO, NUMBER, pause))


def merge_once_queued(pull_request: FakePullRequest) -> None:
    if pull_request.in_merge_queue:
        pull_request.in_merge_queue = False
        pull_request.state = "MERGED"


def test_a_pr_left_out_of_the_queue_is_added_once_the_merge_queue_wait_passes(
    monkeypatch: pytest.MonkeyPatch, set_waiting_script: SetWaitingScript
) -> None:
    set_waiting_script(merge_queue_wait_minutes=9)
    api = left_out(auto_merge=True, checks={"doc-check": -10, "make-check": 7.5})
    slow_check = api.pull_request.checks[1]
    slow_check.conclusion = None
    api.pull_request.checks_passed = False

    def finish_the_slow_check_then_merge() -> None:
        if api.now >= 8:
            slow_check.conclusion = "SUCCESS"
            api.pull_request.checks_passed = True
        merge_once_queued(api.pull_request)

    line = wait(monkeypatch, api, finish_the_slow_check_then_merge)

    # TR-687-1: the first look at least 9 minutes after 7.5, when the last check ended.
    assert api.added_at == [17]
    # TR-607-1.
    assert line == "merged"


def test_a_pr_whose_auto_merge_is_off_isnt_added_while_its_off(
    monkeypatch: pytest.MonkeyPatch, set_waiting_script: SetWaitingScript
) -> None:
    set_waiting_script(merge_queue_wait_minutes=9)
    api = left_out(auto_merge=False, checks={"make-check": -10})

    def turn_on_auto_merge_after_20_minutes() -> None:
        if api.now >= 20:
            api.pull_request.auto_merge = True
        merge_once_queued(api.pull_request)

    wait(monkeypatch, api, turn_on_auto_merge_after_20_minutes)

    # TR-687-1.
    assert len(api.added_at) == 1
    assert api.added_at[0] >= 20


def test_adding_a_left_out_pr_doesnt_use_up_a_try(
    monkeypatch: pytest.MonkeyPatch, set_waiting_script: SetWaitingScript
) -> None:
    set_waiting_script(merge_queue_wait_minutes=9, retry_limit=1)
    api = left_out(auto_merge=True, checks={"make-check": -10})
    removals: list[JsonValue] = [
        {"__typename": "RemovedFromMergeQueueEvent", "reason": "failed_checks"}
    ]

    def remove_once_then_merge() -> None:
        if api.pull_request.in_merge_queue and removals:
            api.pull_request.in_merge_queue = False
            api.pull_request.timeline.append(removals.pop())
        else:
            merge_once_queued(api.pull_request)

    line = wait(monkeypatch, api, remove_once_then_merge)

    # TR-687-1.
    assert len(api.added_at) == 1
    # TR-607-2.
    assert api.github.mutations.count("EnablePullRequestAutoMerge") == 1
    assert line == "merged"
