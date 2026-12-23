import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from software_factory.github import wait_for_merge as command
from software_factory.github.fake_github import (
    REPO,
    FakeCheck,
    FakeGitHub,
    FakePullRequest,
)
from software_factory.github.wait_for_merge import wait_for_merge

if TYPE_CHECKING:
    from collections.abc import Callable

    from pydantic import JsonValue

    from software_factory.github.conftest import SetWaitingScript

pytestmark = pytest.mark.usefixtures("set_waiting_script")

NUMBER = 39

HEAD = "1ebbe64c911100387aa6395ce3fed40ab8205e9e"

# More looks than any of these tests needs, so a command that never ends fails the
# test rather than hanging it.
MOST_PAUSES = 20


# The event GitHub gave when it added a test PR on another repo to its merge queue.
ADDED: JsonValue = {
    "__typename": "AddedToMergeQueueEvent",
    "id": "ATMQE_lADOVtigos8AAAABmXxqLs8AAAAI_ZR79w",
    "createdAt": "2026-12-08T11:49:49Z",
    "actor": {"login": "nimbusscale"},
    "enqueuer": {"login": "nimbusscale"},
    "mergeQueue": {"id": "MQ_kwDOVtigos4ABhJu"},
}


class NeverEndedError(BaseException):
    """Raised from the pause, past any `except Exception` in the command."""


def queued_pull_request() -> FakePullRequest:
    """A PR in the merge queue, whose checks have passed."""
    return FakePullRequest(
        number=NUMBER,
        base="main",
        head="factory/issue-7-20261208-120000",
        title="Deal the tiles",
        body="Deals the tiles.",
        checks_passed=True,
        in_merge_queue=True,
        head_oid=HEAD,
        checks=[FakeCheck(name="make-check", conclusion="SUCCESS")],
        timeline=[ADDED],
    )


def wait(github: FakeGitHub, step: Callable[[FakePullRequest], None]) -> str:
    """Runs the command on the fake's PR, and hands back the last line it prints.

    `step` moves the PR on at each pause, as time passing would.
    """
    pauses = 0

    async def pause() -> None:
        nonlocal pauses
        pauses += 1
        if pauses > MOST_PAUSES:
            raise NeverEndedError
        step(github.pull_requests[0])

    return asyncio.run(wait_for_merge(github, REPO, NUMBER, pause))


def test_the_command_ends_when_the_pr_merges() -> None:
    github = FakeGitHub(
        requires_merge_queue=True, pull_requests=[queued_pull_request()]
    )

    def merge(pull_request: FakePullRequest) -> None:
        pull_request.in_merge_queue = False
        pull_request.state = "MERGED"

    # TR-607-1.
    assert wait(github, merge) == "merged"


def test_the_command_ends_when_the_pr_closes() -> None:
    github = FakeGitHub(
        requires_merge_queue=True, pull_requests=[queued_pull_request()]
    )

    def close(pull_request: FakePullRequest) -> None:
        pull_request.in_merge_queue = False
        pull_request.state = "CLOSED"

    # TR-607-1.
    assert wait(github, close) == "closed"


def test_the_command_ends_when_the_pr_conflicts() -> None:
    github = FakeGitHub(
        requires_merge_queue=True, pull_requests=[queued_pull_request()]
    )

    def conflict(pull_request: FakePullRequest) -> None:
        pull_request.in_merge_queue = False
        pull_request.mergeable = "CONFLICTING"

    # TR-607-1.
    assert wait(github, conflict) == "conflict"


def test_the_command_ends_when_checks_pass_with_no_merge_queue() -> None:
    pull_request = queued_pull_request()
    pull_request.in_merge_queue = False
    pull_request.checks_passed = False
    pull_request.checks = [FakeCheck(name="make-check", conclusion=None)]
    pull_request.timeline = []
    github = FakeGitHub(requires_merge_queue=False, pull_requests=[pull_request])

    def pass_checks(pull_request: FakePullRequest) -> None:
        pull_request.checks[0].conclusion = "SUCCESS"
        pull_request.checks_passed = True

    # TR-607-1.
    assert wait(github, pass_checks) == "checks passed"


def test_passed_checks_dont_end_the_command_on_a_merge_queue_branch() -> None:
    pull_request = queued_pull_request()
    pull_request.in_merge_queue = False
    pull_request.auto_merge = True
    pull_request.checks_passed = False
    pull_request.checks = [FakeCheck(name="make-check", conclusion=None)]
    pull_request.timeline = []
    github = FakeGitHub(requires_merge_queue=True, pull_requests=[pull_request])

    def pass_checks_then_merge(pull_request: FakePullRequest) -> None:
        if pull_request.checks[0].conclusion is None:
            pull_request.checks[0].conclusion = "SUCCESS"
            pull_request.checks_passed = True
            pull_request.in_merge_queue = True
        else:
            pull_request.in_merge_queue = False
            pull_request.state = "MERGED"

    # TR-607-1: only a branch with no merge queue ends on passed checks.
    assert wait(github, pass_checks_then_merge) == "merged"


def test_a_blocked_pr_isnt_added_to_the_merge_queue_while_its_blocked(
    monkeypatch: pytest.MonkeyPatch, set_waiting_script: SetWaitingScript
) -> None:
    set_waiting_script(merge_queue_wait_minutes=30, failed_look_limit=5)
    pull_request = queued_pull_request()
    pull_request.in_merge_queue = False
    pull_request.auto_merge = True
    pull_request.blocked = True
    pull_request.timeline = []
    github = FakeGitHub(requires_merge_queue=True, pull_requests=[pull_request])
    long_after_the_checks = datetime(2026, 12, 8, 13, 0, tzinfo=UTC)
    monkeypatch.setattr(command, "read_wall_clock", lambda: long_after_the_checks)
    # The looks at which the PR is blocked, more than the failed look limit, so
    # refused requests to add it would end the command.
    looks_blocked = 15

    def unblock_then_merge(pull_request: FakePullRequest) -> None:
        looks = github.operations.count("ReadPullRequestToWaitFor")
        if looks <= looks_blocked:
            # TR-687-1.
            assert "EnqueuePullRequest" not in github.mutations
        pull_request.blocked = looks < looks_blocked
        if pull_request.in_merge_queue:
            pull_request.in_merge_queue = False
            pull_request.state = "MERGED"

    line = wait(github, unblock_then_merge)

    # TR-687-1.
    assert github.mutations == ["EnqueuePullRequest"]
    # TR-607-1.
    assert line == "merged"


def test_the_command_ends_when_the_merge_queue_removes_the_pr_with_no_reason() -> None:
    github = FakeGitHub(
        requires_merge_queue=True, pull_requests=[queued_pull_request()]
    )
    removal: JsonValue = {
        "__typename": "RemovedFromMergeQueueEvent",
        "id": "RFMQE_no_reason",
        "reason": None,
        "createdAt": "2026-12-08T11:50:40Z",
        "beforeCommit": {"oid": "0c48c651d6eb930849aa830ca3a8f83207d8699a"},
        "enqueuer": {"login": "github-merge-queue[bot]"},
        "actor": {"login": "github-merge-queue"},
        "mergeQueue": {"id": "MQ_kwDOVtigos4ABhJu"},
        "pullRequest": {"number": NUMBER},
    }

    def remove(pull_request: FakePullRequest) -> None:
        if pull_request.in_merge_queue:
            pull_request.in_merge_queue = False
            pull_request.timeline.append(removal)

    line = wait(github, remove)

    # TR-607-1.
    assert line == "removed: GitHub gave no reason"
    # TR-607-2, TR-607-3: a removal with no reason isn't one for a failed check, so
    # the PR isn't added to the merge queue again.
    assert "EnablePullRequestAutoMerge" not in github.mutations
