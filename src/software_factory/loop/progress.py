"""How far a run has got: the jobs its progress comment lists, kept in the run folder so
a resumed run can read them back, the updates of the comment, and the lines the run
prints."""

import asyncio
import sys
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from software_factory.config import TimeZoneName, factory_config
from software_factory.github.api import GitHubError
from software_factory.github.changes import GitHubChange
from software_factory.github.issue import edit_comment, find_comment, post_comment

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterator
    from datetime import datetime
    from pathlib import Path

    from software_factory.github.api import GraphQL

ADMISSION_PHASE = "Admission phase"
CHECK_STEP = "Check step"
COMMENT_CHECK = "Comment check"

DASH = "\N{EN DASH}"

ABORTED = "Aborted."
STOPPED = "Stopped."

# Ends a job, with a few words or a count that say how it ended.
type EndJob = Callable[[str], None]


class ListedJob(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    started_at: AwareDatetime
    # None for a job that goes, and for one whose end the run couldn't write down, such
    # as when its machine stopped.
    ended_at: AwareDatetime | None = None
    # How the job ended, or None while it goes.
    ended: str | None = None


class KeptProgress(BaseModel):
    """What the run folder's progress file holds (TD-745-1)."""

    model_config = ConfigDict(extra="forbid")

    # None when a resumed run couldn't read when the run started.
    started_at: AwareDatetime | None
    resumed_at: list[AwareDatetime] = Field(default_factory=list)
    time_zone: TimeZoneName
    jobs: list[ListedJob] = Field(default_factory=list)
    # The progress comment's node ID, or None while the run knows of none.
    comment_id: str | None = None
    # Whether the run has sent a request to post the comment.
    tried_to_post: bool = False
    # How the run ended, or None while it goes.
    run_ended: str | None = None


@dataclass
class Progress:
    graphql: GraphQL
    clock: Callable[[], datetime]
    # The run folder's progress file, or None to keep no file and post no comment.
    path: Path | None
    kept: KeptProgress
    # The node ID of the run's issue, once the admission phase has ended without
    # refusing the run.
    issue_id: str | None = None
    # The URL of the run's PR while a continuation goes, or None in any other run.
    continued_pull_request: str | None = None
    # Whether something changed since the last update was sent.
    unsent: bool = False
    # Sends the updates, one at a time, and hands back why the last one failed, or None
    # when it got through.
    sender: asyncio.Task[GitHubError | None] | None = None

    def admitted(self, issue_id: str, time_zone: str) -> None:
        """Meets FR-745-1."""
        self.issue_id = issue_id
        self.kept.time_zone = time_zone
        self.changed()

    @contextmanager
    def job(self, name: str, when_it_fails: str = ABORTED) -> Iterator[EndJob]:
        """Lists a job that starts as the block does. The block is given what ends the
        job. A block that raises before then ends it too, with `when_it_fails`, or as
        stopped when the block was cancelled."""
        job = ListedJob(name=name, started_at=self.clock())
        self.kept.jobs.append(job)
        self.tell(job.started_at, f"{name} started.")
        self.changed()

        def end(how: str) -> None:
            if job.ended is not None:
                return
            job.ended_at = self.clock()
            job.ended = how
            self.tell(job.ended_at, f"{name} ended. {how}")
            self.changed()

        try:
            yield end
        except asyncio.CancelledError:
            end(STOPPED)
            raise
        except Exception:
            end(when_it_fails)
            raise

    async def run_ended(self, how: str) -> GitHubChange | None:
        """Meets FR-745-4. Waits until the last update is sent, or has failed, and hands
        it back, or None when the run has no progress comment."""
        if not self.has_comment():
            return None
        self.kept.run_ended = how
        self.changed()
        error = None if self.sender is None else await self.sender
        return GitHubChange("Update the progress comment", error)

    def has_comment(self) -> bool:
        """Whether the run has a progress comment, or its next update posts one."""
        return self.path is not None and (
            self.issue_id is not None or self.kept.comment_id is not None
        )

    def tell(self, at: datetime, what: str) -> None:
        """Meets FR-745-7."""
        zone = at.astimezone(ZoneInfo(self.kept.time_zone))
        try:
            sys.stdout.write(f"{self.time(at)} {zone:%Z}: {what}\n")
            # Python otherwise holds back output that doesn't go to a terminal.
            sys.stdout.flush()
        except OSError as error:
            # Meets TR-745-3.
            warn(f"A line of the run's progress couldn't be printed: {error}")

    def changed(self) -> None:
        """Keeps the progress, and starts an update of the comment, which the run
        doesn't wait for."""
        self.keep()
        if not self.has_comment():
            return
        self.unsent = True
        if self.sender is None or self.sender.done():
            self.sender = asyncio.create_task(self.send_updates())

    def keep(self) -> None:
        """Keeps the progress in the progress file. Meets TR-745-2."""
        if self.path is None:
            return
        # Written whole, then moved into place, so a stop never leaves half a file.
        whole = self.path.with_name(f"{self.path.name}.new")
        try:
            whole.write_text(self.kept.model_dump_json() + "\n", encoding="utf-8")
            whole.replace(self.path)
        except OSError as error:
            warn(f"The run's progress couldn't be kept: {error}")

    async def send_updates(self) -> GitHubError | None:
        """Sends the whole comment as it stands, until nothing has changed since. Only
        one request goes at a time, so an older update never overwrites a newer one, and
        each one makes up for one that failed. Hands back why the last one failed, or
        None when it got through."""
        error = None
        while self.unsent:
            self.unsent = False
            # Meets FR-745-6: whatever keeps an update from getting through is handed
            # back here, not raised.
            [error] = await asyncio.gather(self.send(), return_exceptions=True)
            if error is not None:
                warn(f"The progress comment couldn't be updated: {error}")
        if error is None or isinstance(error, GitHubError):
            return error
        return GitHubError(repr(error))

    async def send(self) -> None:
        kept = self.kept
        if kept.comment_id is None and self.issue_id is not None and kept.tried_to_post:
            # Meets TR-745-4.
            kept.comment_id = await within_the_limit(
                find_comment(self.graphql, self.issue_id, self.mark())
            )
            self.keep()
        if kept.comment_id is not None:
            await within_the_limit(
                edit_comment(self.graphql, kept.comment_id, self.text())
            )
        elif self.issue_id is not None:
            kept.tried_to_post = True
            self.keep()
            kept.comment_id = await within_the_limit(
                post_comment(self.graphql, self.issue_id, self.text())
            )
            self.keep()

    def mark(self) -> str:
        """The comment's last line, which GitHub doesn't show. It tells this run's
        progress comment from the issue's other comments."""
        first = self.kept.started_at or self.kept.resumed_at[0]
        return f"<!-- progress of the run of {first.isoformat()} -->"

    def text(self) -> str:
        """The whole progress comment."""
        parts = [self.kept.run_ended or f"**Now:** {self.now()}"]
        if self.kept.started_at is not None:
            parts.append(f"Run started {self.full_time(self.kept.started_at)}")
        parts += [f"Run resumed {self.full_time(at)}" for at in self.kept.resumed_at]
        parts.append("\n".join(self.line(job) for job in self.kept.jobs))
        parts.append(self.mark())
        return "\n\n".join(parts) + "\n"

    def now(self) -> str:
        going = [
            f"{job.name}, since {self.time(job.started_at)}"
            for job in self.kept.jobs
            if job.ended is None
        ]
        return "; ".join(going) or "Between jobs"

    def line(self, job: ListedJob) -> str:
        line = f"- **{job.name}:** {self.time(job.started_at)} {DASH}"
        if job.ended_at is not None:
            line += f" {self.time(job.ended_at)}."
        return line if job.ended is None else f"{line} {job.ended}"

    def time(self, at: datetime) -> str:
        """The time. It has its date too when it's on a later day than the run's start
        (FR-745-11), or when the run's start isn't known."""
        zone = ZoneInfo(self.kept.time_zone)
        local = at.astimezone(zone)
        first = self.kept.started_at
        if first is None or local.date() > first.astimezone(zone).date():
            return f"{local:%b %-d, %-I:%M %p}"
        return f"{local:%-I:%M %p}"

    def full_time(self, at: datetime) -> str:
        local = at.astimezone(ZoneInfo(self.kept.time_zone))
        return f"{local:%b %-d, %Y, %-I:%M %p %Z}"


def new_progress(started_at: datetime) -> KeptProgress:
    return KeptProgress(
        started_at=started_at, time_zone=factory_config().settings.time_zone
    )


def resumed_progress(path: Path | None, resumed_at: datetime) -> KeptProgress:
    """Meets FR-745-5. The progress at `path`, for a run resumed at `resumed_at`. A job
    that was going when the run stopped counts as stopped.

    Meets TR-745-2: a progress file that's missing, or doesn't fit its schema (TR-14),
    gives a progress with no jobs and no comment, so the next update posts a new one.
    """
    kept = KeptProgress(started_at=None, time_zone=factory_config().settings.time_zone)
    if path is not None:
        try:
            kept = KeptProgress.model_validate_json(path.read_bytes())
        except (OSError, ValidationError) as error:
            warn(f"The run's progress before its resume couldn't be read: {error}")
    for job in kept.jobs:
        if job.ended is None:
            job.ended = STOPPED
    kept.resumed_at.append(resumed_at)
    kept.run_ended = None
    return kept


@contextmanager
def role_job(progress: Progress | None, role: str) -> Iterator[EndJob]:
    """Lists a job of the role named `role`, as `Progress.job` does, or lists nothing
    when `progress` is None."""
    if progress is None:
        yield lambda _: None
        return
    with progress.job(f"{role[0].upper()}{role[1:]}") as end:
        yield end


def counted(count: int, what: str) -> str:
    """The count with `what`, such as "3 findings"."""
    return f"{count} {what}" if count == 1 else f"{count} {what}s"


def warn(message: str) -> None:
    # The run goes on when standard error can't be written to either.
    with suppress(OSError):
        sys.stderr.write(f"{message}\n")


async def within_the_limit[T](request: Awaitable[T]) -> T:
    """Meets TR-745-1."""
    seconds = factory_config().progress_comment.request_time_limit_seconds
    try:
        async with asyncio.timeout(seconds):
            return await request
    except TimeoutError as error:
        message = f"A request to GitHub took over {seconds} seconds."
        raise GitHubError(message) from error
