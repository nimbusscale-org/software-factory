import asyncio
import sys
from typing import TYPE_CHECKING

import pytest

from software_factory.github import wait_for_merge as command
from software_factory.github.api import GitHubError
from software_factory.github.fake_github import (
    REPO,
    FakeCheck,
    FakeCommit,
    FakeGitHub,
    FakePullRequest,
)
from software_factory.github.wait_for_merge import wait_for_merge

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from pydantic import JsonValue

NUMBER = 39

HEAD = "1ebbe64c911100387aa6395ce3fed40ab8205e9e"

MERGE_COMMIT = "0c48c651d6eb930849aa830ca3a8f83207d8699a"

BASE = "9d1c2b7a4e6f8a0b1c2d3e4f5a6b7c8d9e0f1a2b"

NEW_HEAD = "2fccf75d022211498bb7406fd4ff94b9319f9f0b"

MOST_PAUSES = 20

ADDED: JsonValue = {"__typename": "AddedToMergeQueueEvent", "id": "ATMQE_1"}


class NeverEndedError(BaseException):
    """Raised from the pause, past any `except Exception` in the command."""


def removal(reason: str | None) -> JsonValue:
    return {
        "__typename": "RemovedFromMergeQueueEvent",
        "id": f"RFMQE_{reason}",
        "reason": reason,
        "beforeCommit": {"oid": MERGE_COMMIT},
    }


def queued_pull_request() -> FakePullRequest:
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
    pauses = 0

    async def pause() -> None:
        nonlocal pauses
        pauses += 1
        if pauses > MOST_PAUSES:
            raise NeverEndedError
        step(github.pull_requests[0])

    return asyncio.run(wait_for_merge(github, REPO, NUMBER, pause))


def remove_for(reason: str) -> Callable[[FakePullRequest], None]:
    def remove(pull_request: FakePullRequest) -> None:
        if pull_request.in_merge_queue:
            pull_request.in_merge_queue = False
            pull_request.timeline.append(removal(reason))

    return remove


def test_check_failed_names_the_check_that_failed_in_the_merge_queue() -> None:
    github = FakeGitHub(
        requires_merge_queue=True,
        pull_requests=[queued_pull_request()],
        commits={
            MERGE_COMMIT: FakeCommit(
                parents=[BASE, HEAD],
                checks=[FakeCheck(name="make-check", conclusion="FAILURE")],
            )
        },
    )

    # TR-607-1.
    assert wait(github, remove_for("failed_checks")) == "check failed: make-check"


def test_a_head_that_isnt_a_parent_of_the_merge_commit_isnt_counted() -> None:
    pull_request = queued_pull_request()
    pull_request.in_merge_queue = False
    pull_request.head_oid = NEW_HEAD
    push: JsonValue = {"__typename": "PullRequestCommit"}
    pull_request.timeline = [push, ADDED, removal("failed_checks")]
    github = FakeGitHub(
        requires_merge_queue=True,
        pull_requests=[pull_request],
        commits={MERGE_COMMIT: FakeCommit(parents=[BASE, HEAD])},
    )

    line = wait(github, lambda _: None)

    # TR-607-3.
    assert "EnablePullRequestAutoMerge" not in github.mutations
    assert line == "removed: failed_checks"


def test_a_removal_for_a_timed_out_check_queues_the_pr_once_more() -> None:
    github = FakeGitHub(
        requires_merge_queue=True, pull_requests=[queued_pull_request()]
    )

    line = wait(github, remove_for("checks_timed_out"))

    # TR-607-2, TR-607-3.
    assert github.mutations.count("EnablePullRequestAutoMerge") == 1
    assert line.startswith("check failed")


def test_a_removal_before_the_first_look_queues_the_pr_once_more() -> None:
    pull_request = queued_pull_request()
    pull_request.in_merge_queue = False
    pull_request.timeline.append(removal("failed_checks"))
    github = FakeGitHub(requires_merge_queue=True, pull_requests=[pull_request])

    line = wait(github, remove_for("failed_checks"))

    # TR-607-2, TR-607-3: with no look before the removal, the timeline shows the PR
    # had no push since it joined the merge queue.
    assert github.mutations.count("EnablePullRequestAutoMerge") == 1
    assert line.startswith("check failed")


def test_a_push_while_in_the_merge_queue_isnt_counted_as_the_queued_head() -> None:
    github = FakeGitHub(
        requires_merge_queue=True, pull_requests=[queued_pull_request()]
    )
    push: JsonValue = {"__typename": "PullRequestCommit"}

    def push_then_remove(pull_request: FakePullRequest) -> None:
        if pull_request.head_oid == HEAD:
            pull_request.head_oid = NEW_HEAD
            pull_request.timeline.append(push)
        elif pull_request.in_merge_queue:
            pull_request.in_merge_queue = False
            pull_request.timeline.append(removal("failed_checks"))

    line = wait(github, push_then_remove)

    # TR-607-3: the timeline shows a push since the PR joined the merge queue.
    assert "EnablePullRequestAutoMerge" not in github.mutations
    assert line == "removed: failed_checks"


def test_skipped_and_neutral_checks_count_as_passed() -> None:
    pull_request = queued_pull_request()
    pull_request.in_merge_queue = False
    pull_request.checks = [
        FakeCheck(name="make-check", conclusion="SKIPPED"),
        FakeCheck(name="docs", conclusion="NEUTRAL"),
    ]
    pull_request.timeline = []
    github = FakeGitHub(requires_merge_queue=False, pull_requests=[pull_request])

    # TR-607-6, TR-607-1.
    assert wait(github, lambda _: None) == "checks passed"


def test_a_cancelled_check_counts_as_failed_and_runs_once_more() -> None:
    pull_request = queued_pull_request()
    pull_request.in_merge_queue = False
    pull_request.checks = [FakeCheck(name="make-check", conclusion="CANCELLED")]
    pull_request.timeline = []
    github = FakeGitHub(requires_merge_queue=False, pull_requests=[pull_request])

    def cancel_the_rerun(pull_request: FakePullRequest) -> None:
        pull_request.checks[0].conclusion = "CANCELLED"

    line = wait(github, cancel_the_rerun)

    # TR-607-6, TR-607-2.
    assert pull_request.checks[0].reruns == 1
    assert line == "check failed: make-check"


def test_a_pr_with_no_checks_doesnt_end_with_checks_passed() -> None:
    pull_request = queued_pull_request()
    pull_request.in_merge_queue = False
    pull_request.checks = []
    pull_request.timeline = []
    github = FakeGitHub(requires_merge_queue=False, pull_requests=[pull_request])

    def start_then_pass_checks(pull_request: FakePullRequest) -> None:
        if not pull_request.checks:
            pull_request.checks = [FakeCheck(name="make-check")]
        else:
            pull_request.checks[0].conclusion = "SUCCESS"

    line = wait(github, start_then_pass_checks)

    # TR-607-1: checks passed needs at least one check.
    assert line == "checks passed"
    assert github.operations.count("ReadPullRequestToWaitFor") == 3


def test_a_failed_request_after_the_first_look_is_sent_again() -> None:
    github = FakeGitHub(
        requires_merge_queue=True, pull_requests=[queued_pull_request()]
    )
    failures = ["the first look after the pause"]

    class Flaky:
        async def __call__(
            self, query: str, variables: Mapping[str, JsonValue], /
        ) -> JsonValue:
            if github.operations and failures:
                failures.pop()
                message = "A request to GitHub failed: gh: HTTP 502"
                raise GitHubError(message)
            return await github(query, variables)

        async def post(self, path: str, /) -> JsonValue:
            return await github.post(path)

    def merge(pull_request: FakePullRequest) -> None:
        pull_request.in_merge_queue = False
        pull_request.state = "MERGED"

    async def pause() -> None:
        merge(github.pull_requests[0])

    line = asyncio.run(wait_for_merge(Flaky(), REPO, NUMBER, pause))

    # TR-607-4.
    assert line == "merged"
    assert not failures


def run_main(
    github: FakeGitHub, monkeypatch: pytest.MonkeyPatch, *arguments: str
) -> None:
    async def no_pause() -> None:
        github.pull_requests[0].state = "MERGED"

    monkeypatch.setattr(command, "gh_graphql", github)
    monkeypatch.setattr(command, "sleep", no_pause)
    monkeypatch.setattr(sys, "argv", ["wait-for-merge", *arguments])
    command.main()


def test_the_command_fails_on_a_pr_that_isnt_there(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    github = FakeGitHub(pull_requests=[queued_pull_request()])

    with pytest.raises(SystemExit) as error:
        run_main(github, monkeypatch, str(REPO), str(NUMBER + 1))

    # TR-607-5.
    assert error.value.code != 0
    assert f"number of {NUMBER + 1}" in str(error.value.code)


def test_the_command_fails_on_arguments_that_dont_name_a_repo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    github = FakeGitHub(pull_requests=[queued_pull_request()])

    with pytest.raises(SystemExit) as error:
        run_main(github, monkeypatch, "not-a-repo", str(NUMBER))

    # TR-607-5.
    assert error.value.code != 0
    assert github.operations == []


def test_the_command_exits_with_0_when_it_ends(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    github = FakeGitHub(
        requires_merge_queue=True, pull_requests=[queued_pull_request()]
    )

    run_main(github, monkeypatch, str(REPO), str(NUMBER))

    # TR-607-1, TR-607-5.
    assert capsys.readouterr().out.splitlines()[-1] == "merged"
