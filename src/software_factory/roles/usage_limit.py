"""The usage limit of the owner's Claude subscription that a session reached
(FR-381-11)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from claude_agent_sdk import RateLimitEvent


@dataclass(frozen=True)
class UsageLimit:
    # The limit's type, such as `five_hour` or `seven_day`, as the rate limit event
    # gives it, or None when the event gives none.
    limit_type: str | None
    # None when the event doesn't say when the limit resets.
    resets_at: datetime | None


def reached_limit(event: RateLimitEvent) -> UsageLimit | None:
    """The limit the event says was reached, or None when it says no limit was."""
    info = event.rate_limit_info
    if info.status != "rejected":
        return None
    resets_at = None
    if info.resets_at is not None:
        resets_at = datetime.fromtimestamp(info.resets_at, UTC)
    return UsageLimit(info.rate_limit_type, resets_at)


def limit_sentence(limit: UsageLimit) -> str:
    """A sentence that names the limit and when it resets, leaving out each of the two
    the limit doesn't give (FR-381-11)."""
    named = (
        "a usage limit of the Claude subscription"
        if limit.limit_type is None
        else f"the `{limit.limit_type}` usage limit of the Claude subscription"
    )
    if limit.resets_at is None:
        return f"It reached {named}."
    resets = limit.resets_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    return f"It reached {named}, which resets at {resets}."
