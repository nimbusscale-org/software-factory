"""The usage limit of the owner's Claude subscription, as a session's rate limit events
give it (FR-381-11)."""

from dataclasses import dataclass
from datetime import UTC, datetime

from claude_agent_sdk import Message, RateLimitEvent


@dataclass(frozen=True)
class UsageLimit:
    """A usage limit a session reached."""

    # The limit's type, as the rate limit event gives it, such as `five_hour`, or None
    # when the event gives none.
    limit_type: str | None
    # When the limit resets, or None when the event doesn't say.
    resets_at: datetime | None

    def __str__(self) -> str:
        limit = "a limit of an unknown type"
        if self.limit_type is not None:
            limit = f"the `{self.limit_type}` limit"
        if self.resets_at is None:
            return f"{limit}, at a reset time the rate limit event didn't give"
        return f"{limit}, which resets at {self.resets_at:%Y-%m-%d %H:%M} UTC"


@dataclass
class UsageLimitWatch:
    """Watches a session's messages for the usage limit."""

    # The limit of the last rate limit event that said a limit was reached, or None
    # when no event has.
    reached: UsageLimit | None = None

    def see(self, message: Message) -> None:
        if not isinstance(message, RateLimitEvent):
            return
        info = message.rate_limit_info
        if info.status != "rejected":
            return
        resets_at = None
        if info.resets_at is not None:
            resets_at = datetime.fromtimestamp(info.resets_at, UTC)
        self.reached = UsageLimit(info.rate_limit_type, resets_at)

    def reason(self, reason: str) -> str:
        """`reason`, with the limit the session reached when it reached one."""
        if self.reached is None:
            return reason
        return (
            f"{reason}\n\nIt reached the usage limit of the owner's Claude"
            f" subscription: {self.reached}."
        )
