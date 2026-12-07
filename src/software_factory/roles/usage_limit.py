"""The usage limit of the owner's Claude subscription, as a session's rate limit events
give it (FR-381-11)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from claude_agent_sdk import RateLimitEvent


@dataclass(frozen=True)
class UsageLimit:
    # The limit's type, as the rate limit event gives it, such as `five_hour`.
    limit_type: str
    resets_at: datetime

    def reason(self) -> str:
        """A sentence that names the limit and when it resets."""
        return (
            f"It reached the {self.limit_type} usage limit of the owner's Claude"
            f" subscription, which resets at {self.resets_at:%Y-%m-%d %H:%M} UTC."
        )


def reached_limit(event: RateLimitEvent) -> UsageLimit | None:
    """The limit the event says was reached, or None when it says the session is within
    its limits, or goes on with extra usage, or doesn't say which limit or when it
    resets."""
    info = event.rate_limit_info
    # Claude Code sends the status `rejected` with an overage status of `allowed` or
    # `allowed_warning` when extra usage lets the session go on past the limit.
    if (
        info.status != "rejected"
        or info.overage_status in {"allowed", "allowed_warning"}
        or info.rate_limit_type is None
        or info.resets_at is None
    ):
        return None
    return UsageLimit(
        info.rate_limit_type, datetime.fromtimestamp(info.resets_at, tz=UTC)
    )


def with_limit(reason: str, limit: UsageLimit | None) -> str:
    """`reason`, followed by which usage limit was reached, when one was."""
    return reason if limit is None else f"{reason}\n\n{limit.reason()}"
