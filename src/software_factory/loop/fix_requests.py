"""The fix requests in the run folder, which of them a resume carries on, and the
message that gives it to the implementer."""

from dataclasses import dataclass
from itertools import takewhile
from typing import TYPE_CHECKING

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.loop.job_list import JobList


class FixRequestsError(Exception):
    """A line of the run's fix requests doesn't fit its schema (TR-14). The message says
    why."""


class FixRequestLine(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    # When it was asked for, in UTC.
    asked_at: AwareDatetime


@dataclass(frozen=True)
class FixRequest:
    # `fix-request-` and its place in the file, from 1.
    id: str
    text: str


@dataclass(frozen=True)
class Continuation:
    """A continuation of a run whose newest fix request isn't done."""

    # The one the continuation carries on (FR-744-12).
    newest: FixRequest
    # Each fix request before it, in order.
    earlier: list[FixRequest]
    # Each of `earlier` since the last one that's done, in order (FR-744-22).
    taken_in: list[FixRequest]


def continuation_of(path: Path | None, jobs: JobList) -> Continuation | None:
    """The continuation that a resume carries on, from the fix requests at `path`. None
    when the run hasn't opened its PR, or has no fix request that isn't done.

    Raises FixRequestsError when a line doesn't fit its schema.
    """
    if path is None or not jobs.holds_finish("pull_request") or not path.is_file():
        return None
    requests = read_fix_requests(path)
    if not requests or jobs.on_the_pr(requests[-1].id):
        return None
    *earlier, newest = requests
    not_done = list(takewhile(lambda r: not jobs.on_the_pr(r.id), reversed(earlier)))
    return Continuation(newest, earlier, taken_in=not_done[::-1])


def read_fix_requests(path: Path) -> list[FixRequest]:
    requests = []
    # Bytes, since `str.splitlines` also splits at characters JSON allows in a string.
    for place, line in enumerate(path.read_bytes().splitlines(), start=1):
        try:
            text = FixRequestLine.model_validate_json(line).text
        except ValidationError as error:
            message = (
                f"Line {place} of the fix requests doesn't fit its schema: {error}"
            )
            raise FixRequestsError(message) from error
        requests.append(FixRequest(f"fix-request-{place}", text))
    return requests


def fix_request_message(continuation: Continuation) -> str:
    """The message that gives the implementer the fix request (FR-744-1), after the text
    of each one it takes in (FR-744-22)."""
    newest, taken_in = continuation.newest, continuation.taken_in
    parts = [
        (
            f"The run's PR is already open, and this is a fix request for it,"
            f" `{newest.id}`. Fix each problem it gives, or decline the problem with a"
            " reason. No round of reviews follows your answer."
        )
    ]
    if taken_in:
        parts.append(
            "The fix request takes in each earlier one whose change isn't on the PR."
            " Their texts come first, in the order they were asked for, and the latest"
            " one's text comes last. Where two disagree, the latest one decides. Answer"
            f" them all as `{newest.id}`."
        )
    # Tags, not headings, since a fix request can have headings of its own.
    parts.extend(
        f"<fix_request>\n{request.text}\n</fix_request>"
        for request in (*taken_in, newest)
    )
    return "\n\n".join(parts) + "\n"
