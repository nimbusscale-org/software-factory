"""The waiting script: `uv run wait-for-merge <owner/name> <PR number>`.

It asks GitHub about the PR every so often, with no model call, until the PR ends one of
the ways TR-607-1 gives, and prints the line for it last. Its exit status is as TR-607-5
says. When nothing else ends the wait, its time limit does (TR-688-1). In the merge
queue, GitHub's own timeout removes a PR whose checks don't report. Before the PR joins
the merge queue, or on a branch that doesn't require it, only the time limit ends a wait
on checks that never start, so the PR's checks should have started before the script
starts.

A check can fail by chance, such as a test that calls a model. So the script tries a
failed check again, with no model call, up to its retry limit, before it ends
(TR-607-2). It doesn't bring the PR's branch up to date with the branch it merges into.
On a branch that requires the merge queue, that wouldn't help, since the merge queue
already tests each PR with that branch's latest commits.

GitHub doesn't document its reasons for a removal from the merge queue as a fixed list,
so the reason text alone doesn't show that a check failed by chance. A PR that conflicts
can't merge as it is, and a PR with a new head commit isn't the code whose check failed.
So the script also checks both (TR-607-3).

Where the branch requires the merge queue, a PR whose checks passed waits for GitHub to
queue it. GitHub can leave out a PR whose auto-merge is on, so after its merge queue
wait the script adds that PR itself (TR-687-1).
"""

import argparse
import asyncio
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.github.api import (
    GitHubError,
    Repo,
    gh_graphql,
    gh_rest_post,
)
from software_factory.github.merge_queue import add_to_merge_queue, join_merge_queue
from software_factory.github.merge_wait_requests import (
    ADDED,
    MERGE_QUEUE_EVENTS,
    PUSHES,
    REMOVAL,
    Check,
    Commit,
    TimelineItem,
    WaitedPullRequest,
    WaitedRepository,
    WaitingApi,
    checks_of,
    head_checks,
    parent_oids,
    read_commit,
    read_pull_request,
    rerun_failed_jobs,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from pydantic import JsonValue

    from software_factory.config import WaitingScript

PAUSE_SECONDS = 60

CLOSED_STATE_LINES = {"MERGED": "merged", "CLOSED": "closed"}

PASSED = frozenset({"SUCCESS", "NEUTRAL", "SKIPPED"})

# The reason GitHub gave for a real removal for a failed check. GitHub's reason for a
# check that timed out hasn't been seen, so any reason that names a timeout counts too.
FAILED_CHECK_REASON = "failed_checks"
TIMEOUT_WORDS = ("timeout", "timed_out")


@dataclass
class Waiter:
    api: WaitingApi
    repo: Repo
    number: int
    settings: WaitingScript
    # The tries this start has made, whichever checks they were for (TR-607-2).
    tries: int = 0
    # The PR's head commit at the last look, or None before the first.
    last_head: str | None = None

    async def settle(self, repository: WaitedRepository) -> str | None:
        """Acts on one look at the PR, and hands back the line the script ends with,
        or None when it waits on."""
        pull_request = repository.pull_request
        try:
            return await self.act(pull_request)
        finally:
            self.last_head = pull_request.head_ref_oid

    async def act(self, pull_request: WaitedPullRequest) -> str | None:
        if pull_request.state in CLOSED_STATE_LINES:
            return CLOSED_STATE_LINES[pull_request.state]
        if pull_request.mergeable == "CONFLICTING":
            return "conflict"
        removal = current_removal(pull_request)
        if removal is not None:
            return await self.after_removal(pull_request, removal)
        if pull_request.is_in_merge_queue:
            return None
        return await self.after_checks(pull_request)

    async def after_checks(self, pull_request: WaitedPullRequest) -> str | None:
        checks = head_checks(pull_request)
        failed = [check for check in checks if has_failed(check)]
        if failed:
            return await self.after_failure(failed)
        passed = bool(checks) and all(check.conclusion in PASSED for check in checks)
        if passed and not pull_request.is_merge_queue_enabled:
            return "checks passed"
        wait_minutes = self.settings.merge_queue_wait_minutes
        if passed and left_out_of_queue(pull_request, checks, wait_minutes):
            await add_to_merge_queue(self.api, pull_request.id)
        return None

    async def after_removal(
        self, pull_request: WaitedPullRequest, removal: TimelineItem
    ) -> str | None:
        # GitHub gives UNKNOWN while it works out whether the PR conflicts.
        if pull_request.mergeable != "MERGEABLE":
            return None
        if not for_failed_check(removal):
            return removed_line(removal)
        tested = removal.before_commit
        merge_commit = (
            None
            if tested is None
            else await read_commit(self.api, self.repo, tested.oid)
        )
        if self.has_new_head(pull_request, merge_commit):
            return removed_line(removal)
        if self.tries >= self.settings.retry_limit:
            checks = [] if merge_commit is None else checks_of(merge_commit)
            return check_failed_line([c for c in checks if has_failed(c)])
        await join_merge_queue(self.api, self.repo, self.number, pull_request.id)
        self.tries += 1
        return None

    def has_new_head(
        self, pull_request: WaitedPullRequest, merge_commit: Commit | None
    ) -> bool:
        """Whether the PR's head commit isn't the one it was queued with (TR-607-3).

        A merge queue that merges with a merge commit tests a commit whose parents
        include the PR's head as it was queued. Under another merge method the head
        isn't a parent, so the removal isn't counted as one for a failed check.
        """
        if merge_commit is not None:
            return pull_request.head_ref_oid not in parent_oids(merge_commit)
        if pushed_since_joining(pull_request):
            return True
        return (
            self.last_head is not None and pull_request.head_ref_oid != self.last_head
        )

    async def after_failure(self, failed: list[Check]) -> str | None:
        if self.tries >= self.settings.retry_limit:
            return check_failed_line(failed)
        for run_id in dict.fromkeys(check.run_id for check in failed):
            if run_id is not None:
                await rerun_failed_jobs(self.api, self.repo, run_id)
        self.tries += 1
        return None


def current_removal(pull_request: WaitedPullRequest) -> TimelineItem | None:
    """The PR's removal from the merge queue, when no later event put the PR back in the
    queue or set it to join."""
    nodes = pull_request.timeline_items.nodes
    events = [node for node in nodes if node.typename in MERGE_QUEUE_EVENTS]
    if pull_request.is_in_merge_queue or not events or events[-1].typename != REMOVAL:
        return None
    return events[-1]


def pushed_since_joining(pull_request: WaitedPullRequest) -> bool:
    """Whether the PR's timeline shows a push since the PR last joined the merge queue,
    or any push when it shows no join."""
    nodes = pull_request.timeline_items.nodes
    joins = [index for index, node in enumerate(nodes) if node.typename == ADDED]
    since = nodes[joins[-1] + 1 :] if joins else nodes
    return any(node.typename in PUSHES for node in since)


def for_failed_check(removal: TimelineItem) -> bool:
    reason = (removal.reason or "").lower()
    return reason == FAILED_CHECK_REASON or any(w in reason for w in TIMEOUT_WORDS)


def left_out_of_queue(
    pull_request: WaitedPullRequest, passed: list[Check], wait_minutes: float
) -> bool:
    """Whether GitHub should have added the PR to the merge queue by now (TR-687-1).
    `passed` is the PR's checks, on a PR that isn't in the merge queue.
    `wait_minutes` is the merge queue wait."""
    if pull_request.auto_merge_request is None:
        return False
    if pull_request.merge_state_status == "BLOCKED":
        return False
    finished = [c.completed_at for c in passed if c.completed_at is not None]
    if len(finished) < len(passed):
        return False
    waited = read_wall_clock() - max(finished)
    # A timedelta can't hold every wait the config allows, so this compares seconds.
    return waited.total_seconds() >= wait_minutes * 60


def has_failed(check: Check) -> bool:
    return check.conclusion is not None and check.conclusion not in PASSED


def removed_line(removal: TimelineItem) -> str:
    if not removal.reason:
        return "removed: GitHub gave no reason"
    return f"removed: {removal.reason}"


def check_failed_line(failed: list[Check]) -> str:
    names = list(dict.fromkeys(check.name for check in failed))
    if not names:
        return "check failed: GitHub named no failed check"
    return f"check failed: {', '.join(names)}"


async def wait_for_merge(
    api: WaitingApi,
    repo: Repo,
    number: int,
    pause: Callable[[], Awaitable[None]],
) -> str:
    """Waits until the PR merges or needs the run supervisor, and hands back the line
    that says which (TR-607-1), or that the time ran out (TR-688-1). `pause` is awaited
    between one look and the next.

    It raises GitHubError when it can't read the PR at its first look (TR-607-5), and
    when the looks in a row with a failed request reach the failed look limit
    (TR-607-4).
    """
    settings = factory_config().waiting_script
    started = read_clock()
    waiter = Waiter(api, repo, number, settings)
    repository: WaitedRepository | None = await read_pull_request(api, repo, number)
    failed_looks = 0
    while True:
        try:
            if repository is None:
                repository = await read_pull_request(api, repo, number)
            line = await waiter.settle(repository)
            failed_looks = 0
        except GitHubError:
            failed_looks += 1
            if failed_looks == settings.failed_look_limit:
                raise
            line = None
        if line is not None:
            return line
        if read_clock() - started >= settings.time_limit_minutes * 60:
            return "ran out of time"
        repository = None
        await pause()


class GhApi:
    """Sends each request with the GitHub CLI, logged in as the machine's user, and ends
    one that takes too long (TR-688-2)."""

    async def __call__(
        self, query: str, variables: Mapping[str, JsonValue], /
    ) -> JsonValue:
        return await within_the_limit(gh_graphql(query, variables))

    async def post(self, path: str, /) -> JsonValue:
        return await within_the_limit(gh_rest_post(path))


async def within_the_limit(request: Awaitable[JsonValue]) -> JsonValue:
    limit = factory_config().waiting_script.request_time_limit_seconds
    try:
        async with asyncio.timeout(limit):
            return await request
    except TimeoutError as error:
        message = f"A request to GitHub took over {limit:g} seconds."
        raise GitHubError(message) from error


async def sleep() -> None:
    await asyncio.sleep(PAUSE_SECONDS)


def read_clock() -> float:
    return time.monotonic()


def read_wall_clock() -> datetime:
    return datetime.now(UTC)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Waits until a PR merges, or needs the run supervisor."
    )
    parser.add_argument("repo", help="the PR's repo, as owner/name")
    parser.add_argument("number", type=int, help="the PR's number")
    arguments = parser.parse_args()
    try:
        repo = Repo.parse(arguments.repo)
        line = asyncio.run(wait_for_merge(GhApi(), repo, arguments.number, sleep))
    except (ValueError, GitHubError) as error:
        sys.exit(str(error))
    sys.stdout.write(f"{line}\n")
