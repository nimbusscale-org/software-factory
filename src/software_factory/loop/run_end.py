"""The record in the run folder of how a run ended (FR-429-2)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict

from software_factory.github.pull_request import UpdatedPullRequest
from software_factory.loop.progress import warn

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.github.changes import GitHubChange
    from software_factory.github.pull_request import PullRequest
    from software_factory.roles.usage_limit import UsageLimit


class RecordedChange(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    change: str
    got_through: bool
    # Why the change didn't get through, or None when it did.
    error: str | None


@dataclass(frozen=True)
class Ending:
    """How a run ends whose work isn't on a PR."""

    # Why it ends, for the owner.
    reason: str
    usage_limit: UsageLimit | None = None
    # The URL of the run's PR when a continuation ends before its change is on it, or
    # None when the run opened none.
    pull_request: str | None = None


class RunEnd(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    outcome: Literal[
        "refused",
        "ended_without_pr",
        "opened_pr",
        "updated_pr",
        "ended_before_pr_update",
    ]
    # Why the run was refused, ended without a PR, or ended before a continuation's
    # change was on its PR, as the run gives it to whoever started it. None when the run
    # opened its PR, or brought it up to date.
    reason: str | None
    # The URL of the run's PR, or None when it opened none.
    pull_request: str | None
    github_changes: list[RecordedChange]
    # The type of the usage limit the run ended on, as the rate limit event gives it,
    # such as `five_hour`, or None when the run didn't end on the usage limit
    # (TD-523-1).
    usage_limit: str | None
    # When that usage limit resets, in UTC, or None when the run didn't end on it.
    usage_limit_resets_at: AwareDatetime | None


def record_refused(path: Path | None, reason: str) -> None:
    write(
        path,
        RunEnd(
            outcome="refused",
            reason=reason,
            pull_request=None,
            github_changes=[],
            usage_limit=None,
            usage_limit_resets_at=None,
        ),
    )


def record_ended(
    path: Path | None, ending: Ending, changes: Sequence[GitHubChange]
) -> None:
    usage_limit, pull_request = ending.usage_limit, ending.pull_request
    limit_type, resets_at = (
        (None, None)
        if usage_limit is None
        else (usage_limit.limit_type, usage_limit.resets_at)
    )
    write(
        path,
        RunEnd(
            outcome="ended_without_pr"
            if pull_request is None
            else "ended_before_pr_update",
            reason=ending.reason,
            pull_request=pull_request,
            github_changes=recorded(changes),
            usage_limit=limit_type,
            usage_limit_resets_at=resets_at,
        ),
    )


def record_on_pr(
    path: Path | None, pull_request: PullRequest, changes: Sequence[GitHubChange]
) -> None:
    """Records the end of a run whose work is on its PR."""
    updated = isinstance(pull_request, UpdatedPullRequest)
    write(
        path,
        RunEnd(
            outcome="updated_pr" if updated else "opened_pr",
            reason=None,
            pull_request=pull_request.url,
            github_changes=recorded(changes),
            usage_limit=None,
            usage_limit_resets_at=None,
        ),
    )


def record_last_update(path: Path | None, update: GitHubChange | None) -> None:
    """Adds the progress comment's last update to the record at `path`. Does nothing
    when there's no update, or no record, as for a run stopped before it ended.

    A failure to write leaves the record as it was, and the run's outcome too."""
    if path is None or update is None or not path.exists():
        return
    # Written whole, then moved into place, so a failure never leaves half a record.
    whole = path.with_name(f"{path.name}.new")
    try:
        run_end = RunEnd.model_validate_json(path.read_bytes())
        changes = [*run_end.github_changes, *recorded([update])]
        write(whole, run_end.model_copy(update={"github_changes": changes}))
        whole.replace(path)
    except OSError as error:
        warn(f"The progress comment's last update couldn't be recorded: {error}")


def recorded(changes: Sequence[GitHubChange]) -> list[RecordedChange]:
    return [
        RecordedChange(
            change=change.change,
            got_through=change.error is None,
            error=None if change.error is None else str(change.error),
        )
        for change in changes
    ]


def write(path: Path | None, run_end: RunEnd) -> None:
    """Does nothing when `path` is None, which keeps no record."""
    if path is None:
        return
    path.write_text(run_end.model_dump_json() + "\n", encoding="utf-8")
