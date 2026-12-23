import asyncio
import copy
import json
from typing import TYPE_CHECKING

import pytest

from software_factory.github.fake_github import (
    REPO,
    FakeCheck,
    FakeGitHub,
    FakePullRequest,
)
from software_factory.github.wait_for_merge import wait_for_merge

if TYPE_CHECKING:
    from collections.abc import Callable

    from software_factory.github.conftest import SetWaitingScript

pytestmark = pytest.mark.usefixtures("set_waiting_script")

# GitHub's response for a real removal from the merge queue for a failed check, of a
# test PR on another repo whose make-check failed only in the merge queue. The
# removal's reason is failed_checks.
SAVED_RESPONSE = """
{"data": {"repository": {"pullRequest": {
  "number": 39,
  "state": "OPEN",
  "headRefOid": "1ebbe64c911100387aa6395ce3fed40ab8205e9e",
  "mergeable": "MERGEABLE",
  "mergeStateStatus": "CLEAN",
  "timelineItems": {"nodes": [
    {"__typename": "AddedToMergeQueueEvent",
     "id": "ATMQE_lADOVtigos8AAAABmXxqLs8AAAAI_ZR79w",
     "createdAt": "2026-12-08T11:49:49Z",
     "actor": {"login": "nimbusscale"},
     "enqueuer": {"login": "nimbusscale"},
     "mergeQueue": {"id": "MQ_kwDOVtigos4ABhJu"}},
    {"__typename": "RemovedFromMergeQueueEvent",
     "id": "RFMQE_lADOVtigos8AAAABmXxqLs8AAAAI_ZXd0w",
     "reason": "failed_checks",
     "createdAt": "2026-12-08T11:50:40Z",
     "beforeCommit": {"oid": "0c48c651d6eb930849aa830ca3a8f83207d8699a"},
     "enqueuer": {"login": "github-merge-queue[bot]"},
     "actor": {"login": "github-merge-queue"},
     "mergeQueue": {"id": "MQ_kwDOVtigos4ABhJu"},
     "pullRequest": {"number": 39}}
  ]}
}}}}
"""

SAVED = json.loads(SAVED_RESPONSE)["data"]["repository"]["pullRequest"]

NUMBER: int = SAVED["number"]

ADDED, REMOVED = SAVED["timelineItems"]["nodes"]

# More looks than any of these tests needs, so a command that never ends fails the
# test rather than hanging it.
MOST_PAUSES = 20


class NeverEndedError(BaseException):
    """Raised from the pause, past any `except Exception` in the command."""


def queued_pull_request() -> FakePullRequest:
    """The saved response's PR, in the merge queue, before GitHub removed it."""
    return FakePullRequest(
        number=NUMBER,
        base="main",
        head="factory/issue-7-20261208-120000",
        title="Deal the tiles",
        body="Deals the tiles.",
        state=SAVED["state"],
        checks_passed=True,
        in_merge_queue=True,
        mergeable=SAVED["mergeable"],
        head_oid=SAVED["headRefOid"],
        checks=[FakeCheck(name="make-check", conclusion="SUCCESS")],
        timeline=[ADDED],
    )


def failing_pull_request() -> FakePullRequest:
    """A PR not in the merge queue, whose one check has failed."""
    pull_request = queued_pull_request()
    pull_request.in_merge_queue = False
    pull_request.checks_passed = False
    pull_request.checks = [FakeCheck(name="make-check", conclusion="FAILURE")]
    pull_request.timeline = []
    return pull_request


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


def fail_the_rerun(pull_request: FakePullRequest) -> None:
    check = pull_request.checks[0]
    if check.reruns == 1 and check.conclusion is None:
        check.conclusion = "FAILURE"


def test_a_removal_for_a_failed_check_queues_the_pr_once_more(
    set_waiting_script: SetWaitingScript,
) -> None:
    set_waiting_script(retry_limit=1)
    github = FakeGitHub(
        requires_merge_queue=True, pull_requests=[queued_pull_request()]
    )
    second_removal = copy.deepcopy(REMOVED)
    second_removal["id"] = "RFMQE_second"
    second_removal["createdAt"] = "2026-12-08T12:10:40Z"
    removals = [REMOVED, second_removal]

    def remove_twice(pull_request: FakePullRequest) -> None:
        if pull_request.in_merge_queue and removals:
            pull_request.in_merge_queue = False
            pull_request.timeline.append(removals.pop(0))

    line = wait(github, remove_twice)

    # TR-607-2.
    assert github.mutations.count("EnablePullRequestAutoMerge") == 1
    # TR-607-1, TR-607-2.
    assert line.startswith("check failed")


def test_a_check_that_fails_before_the_merge_queue_runs_once_more(
    set_waiting_script: SetWaitingScript,
) -> None:
    set_waiting_script(retry_limit=1)
    pull_request = failing_pull_request()
    pull_request.auto_merge = True
    github = FakeGitHub(requires_merge_queue=True, pull_requests=[pull_request])

    line = wait(github, fail_the_rerun)

    # TR-607-2.
    assert pull_request.checks[0].reruns == 1
    # TR-607-1, TR-607-2.
    assert line == "check failed: make-check"


def test_a_check_that_fails_with_no_merge_queue_runs_once_more(
    set_waiting_script: SetWaitingScript,
) -> None:
    set_waiting_script(retry_limit=1)
    pull_request = failing_pull_request()
    github = FakeGitHub(requires_merge_queue=False, pull_requests=[pull_request])

    line = wait(github, fail_the_rerun)

    # TR-607-2.
    assert pull_request.checks[0].reruns == 1
    # TR-607-1, TR-607-2.
    assert line == "check failed: make-check"


def test_checks_that_failed_at_one_look_run_again_in_one_try(
    set_waiting_script: SetWaitingScript,
) -> None:
    set_waiting_script(retry_limit=1)
    pull_request = failing_pull_request()
    pull_request.checks.append(FakeCheck(name="docs", conclusion="FAILURE"))
    github = FakeGitHub(requires_merge_queue=False, pull_requests=[pull_request])

    def pass_the_reruns(pull_request: FakePullRequest) -> None:
        for check in pull_request.checks:
            if check.reruns:
                check.conclusion = "SUCCESS"

    line = wait(github, pass_the_reruns)

    # TR-607-2.
    assert [check.reruns for check in pull_request.checks] == [1, 1]
    # TR-607-1.
    assert line == "checks passed"


def test_a_failed_check_removal_of_a_pr_that_conflicts_isnt_counted() -> None:
    github = FakeGitHub(
        requires_merge_queue=True, pull_requests=[queued_pull_request()]
    )

    def remove_with_a_conflict(pull_request: FakePullRequest) -> None:
        if pull_request.in_merge_queue:
            pull_request.in_merge_queue = False
            pull_request.mergeable = "CONFLICTING"
            pull_request.timeline.append(REMOVED)

    line = wait(github, remove_with_a_conflict)

    # TR-607-3.
    assert "EnablePullRequestAutoMerge" not in github.mutations
    # TR-607-1.
    assert line == "conflict"


def test_a_failed_check_removal_of_a_pr_with_a_new_head_isnt_counted() -> None:
    github = FakeGitHub(
        requires_merge_queue=True, pull_requests=[queued_pull_request()]
    )

    def remove_with_a_new_head(pull_request: FakePullRequest) -> None:
        if pull_request.in_merge_queue:
            pull_request.in_merge_queue = False
            pull_request.head_oid = "2fccf75d022211498bb7406fd4ff94b9319f9f0b"
            pull_request.timeline.append(REMOVED)

    line = wait(github, remove_with_a_new_head)

    # TR-607-3.
    assert "EnablePullRequestAutoMerge" not in github.mutations
    # TR-607-1.
    assert line == "removed: failed_checks"
