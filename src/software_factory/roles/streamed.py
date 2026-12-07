from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeSDKError,
    Message,
    MirrorErrorMessage,
    RateLimitEvent,
    ResultMessage,
)

from software_factory.roles.usage_limit import UsageLimit, reached_limit

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


@dataclass
class Streamed:
    """What a role's session sent, read to its end. The Agent SDK hands the session
    store the transcript's lines until then, which can be after the result, such as
    while a subagent runs in the background."""

    result_message: ResultMessage | None = None
    sdk_error: ClaudeSDKError | None = None
    # Why lines of the session's transcript couldn't be written to the run folder.
    mirror_errors: list[str] = field(default_factory=list)
    # The ID of each reply the role's model made, outside any subagent.
    reply_ids: set[str] = field(default_factory=set)
    # The usage limit the session's last rate limit event says was reached, or None.
    # Only the last event counts, since each one says the limit's state changed.
    usage_limit: UsageLimit | None = None

    async def read(self, messages: AsyncIterator[Message]) -> None:
        try:
            async for message in messages:
                if isinstance(message, ResultMessage):
                    self.result_message = message
                elif isinstance(message, MirrorErrorMessage):
                    self.mirror_errors.append(message.error)
                elif isinstance(message, RateLimitEvent):
                    self.usage_limit = reached_limit(message)
                elif (
                    isinstance(message, AssistantMessage)
                    and message.parent_tool_use_id is None
                    and message.message_id is not None
                ):
                    self.reply_ids.add(message.message_id)
        except ClaudeSDKError as error:
            self.sdk_error = error

    def ended_with_error(self) -> bool:
        """Whether the session ended with an error other than at its turn cap."""
        result_message = self.result_message
        if result_message is None:
            return True
        if result_message.subtype == "error_max_turns":
            return False
        return (
            self.sdk_error is not None
            or result_message.is_error
            or result_message.subtype != "success"
        )
