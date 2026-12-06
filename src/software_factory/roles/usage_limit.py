"""The usage limit of the owner's Claude subscription, as a session's rate limit events
give it (FR-381-11)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from claude_agent_sdk import RateLimitEvent


@dataclass(frozen=True)
class UsageLimit:
    """A usage limit a session reached."""

    # The limit's type as the rate limit event gives it, such as `five_hour`, or None
    # when the event gives none.
    limit_type: str | None
    # When the limit resets, or None when the event doesn't say.
    resets_at: datetime | None


def reached_limit(event: RateLimitEvent) -> UsageLimit | None:
    """The limit the event says the session reached, or None when the session can go
    on."""
    info = event.rate_limit_info
    # Claude Code sends `rejected` with `isUsingOverage` when the plan's limit is used
    # up and the session goes on with extra usage, so the limit doesn't stop it.
    if info.status != "rejected" or info.raw.get("isUsingOverage") is True:
        return None
    resets_at = (
        None if info.resets_at is None else datetime.fromtimestamp(info.resets_at, UTC)
    )
    return UsageLimit(limit_type=info.rate_limit_type, resets_at=resets_at)


def limit_sentence(limit: UsageLimit) -> str:
    """The sentence that ends the reason of a job that aborted on `limit`."""
    name = "a usage limit"
    if limit.limit_type is not None:
        name = f"the `{limit.limit_type}` usage limit"
    if limit.resets_at is None:
        return f"It reached {name}."
    return f"It reached {name}, which resets at {limit.resets_at:%Y-%m-%d %H:%M} UTC."
