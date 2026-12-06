"""The record in the run folder of how a run ended (FR-429-2)."""

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.github.changes import GitHubChange
    from software_factory.roles.usage_limit import UsageLimit


class RecordedChange(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    change: str
    got_through: bool
    # Why the change didn't get through, or None when it did.
    error: str | None


class RunEnd(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    outcome: Literal["refused", "ended_without_pr", "opened_pr"]
    # Why the run was refused or ended without a PR, as the run gives it to whoever
    # started it. None when the run opened its PR.
    reason: str | None
    # The URL of the run's PR, or None when it opened none.
    pull_request: str | None
    github_changes: list[RecordedChange]
    # The type of the usage limit the run ended on, as the rate limit event gives it,
    # such as `five_hour`. None when the run didn't end on the usage limit, or when the
    # event gave no type.
    usage_limit: str | None
    # When that limit resets, in ISO 8601 in UTC. None when the run didn't end on the
    # usage limit, or when the event gave no reset time.
    usage_limit_resets_at: str | None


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


def record_ended_without_pr(
    path: Path | None,
    reason: str,
    changes: Sequence[GitHubChange],
    usage_limit: UsageLimit | None,
) -> None:
    """`usage_limit` is the usage limit the run ended on, or None when it ended on
    none."""
    limit_type, resets_at = None, None
    if usage_limit is not None:
        limit_type = usage_limit.limit_type
        if usage_limit.resets_at is not None:
            resets_at = f"{usage_limit.resets_at:%Y-%m-%dT%H:%M:%SZ}"
    write(
        path,
        RunEnd(
            outcome="ended_without_pr",
            reason=reason,
            pull_request=None,
            github_changes=recorded(changes),
            usage_limit=limit_type,
            usage_limit_resets_at=resets_at,
        ),
    )


def record_opened_pr(
    path: Path | None, pull_request: str, changes: Sequence[GitHubChange]
) -> None:
    write(
        path,
        RunEnd(
            outcome="opened_pr",
            reason=None,
            pull_request=pull_request,
            github_changes=recorded(changes),
            usage_limit=None,
            usage_limit_resets_at=None,
        ),
    )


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
