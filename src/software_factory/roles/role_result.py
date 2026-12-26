"""How the workflow reads what a role's session sent: its result, and why its job
aborts when it does."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeSDKError,
    MirrorErrorMessage,
    RateLimitEvent,
    ResultMessage,
)
from pydantic import BaseModel, ValidationError

from software_factory.roles.definition import ResultModel, RoleDefinition
from software_factory.roles.usage_limit import UsageLimit, UsageLimits

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from claude_agent_sdk import Message


class RoleFailedError(Exception):
    """A role's result, or the lack of one, aborts its job (TR-30, FR-81).

    The message says why, in words for the owner.
    """

    def __init__(self, message: str, usage_limit: UsageLimit | None = None) -> None:
        super().__init__(message)
        # The usage limit the session reached, when it ended with an error after it
        # reached one.
        self.usage_limit = usage_limit


class ReplyInput(BaseModel):
    """The input of one reply, from the `usage` Claude Code gives with it, which holds
    more keys than these."""

    input_tokens: int
    cache_read_input_tokens: int | None = None
    cache_creation_input_tokens: int | None = None

    def total(self) -> int:
        return (
            self.input_tokens
            + (self.cache_read_input_tokens or 0)
            + (self.cache_creation_input_tokens or 0)
        )


def reply_context(usage: object) -> int | None:
    """The tokens of context a reply used, from its `usage`, checked against
    `ReplyInput` (TR-14).

    None when it doesn't fit, in place of an error, so a token count that's missing
    doesn't end the run. A start with no count from any reply is never past the context
    budget (FR-806-1, FR-806-7).
    """
    try:
        return ReplyInput.model_validate(usage).total()
    except ValidationError:
        return None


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
    # The largest context any one of those replies used, or None when none gave it.
    context_used: int | None = None
    usage_limits: UsageLimits = field(default_factory=UsageLimits)

    async def read(self, messages: AsyncIterator[Message]) -> None:
        try:
            async for message in messages:
                if isinstance(message, ResultMessage):
                    self.result_message = message
                elif isinstance(message, RateLimitEvent):
                    self.usage_limits.add(message)
                elif isinstance(message, MirrorErrorMessage):
                    self.mirror_errors.append(message.error)
                elif (
                    isinstance(message, AssistantMessage)
                    and message.parent_tool_use_id is None
                    and message.message_id is not None
                ):
                    self.add_reply(message.message_id, message.usage)
        except ClaudeSDKError as error:
            self.sdk_error = error

    def add_reply(self, message_id: str, usage: object) -> None:
        self.reply_ids.add(message_id)
        context = reply_context(usage)
        if context is not None:
            self.context_used = max(context, self.context_used or 0)


def usage_limit_reached(streamed: Streamed) -> UsageLimit | None:
    """The usage limit the session reached, when it then ended with an error, or
    None."""
    result_message = streamed.result_message
    ended_with_error = (
        streamed.sdk_error is not None
        or result_message is None
        or result_message.is_error
    )
    return streamed.usage_limits.last_reached() if ended_with_error else None


def raise_tool_failure[ResultT: ResultModel](
    definition: RoleDefinition[ResultT],
) -> None:
    """Raises RoleFailedError when a call to a tool the workflow defines failed."""
    for tool in definition.workflow_tools:
        if tool.failures:
            error = tool.failures[0]
            message = f"The {definition.name}'s tool {tool.name} failed: {error}"
            raise RoleFailedError(message) from error


def ended_with_result(name: str, streamed: Streamed) -> ResultMessage:
    """The result message of the role, or of the skill run's session, that `name`
    names. Raises RoleFailedError when it sent none."""
    result_message = streamed.result_message
    sdk_error = streamed.sdk_error
    # When a role ends with an error result, such as at its turn cap, the SDK hands
    # over the result message and then raises. The result message says more than the
    # error does.
    if sdk_error is not None and (
        result_message is None or not result_message.is_error
    ):
        reason = f"The {name} stopped with an error: {sdk_error}"
        raise RoleFailedError(reason) from sdk_error
    if result_message is None:
        reason = f"The {name} ended without a result."
        raise RoleFailedError(reason)
    return result_message


def fitting_result[ResultT: ResultModel](
    definition: RoleDefinition[ResultT], streamed: Streamed
) -> ResultT | None:
    """The result the role handed back, or None when it handed back none that fits
    its result schema. A result whose job aborts counts too."""
    try:
        result_message = ended_with_result(definition.name, streamed)
        return schema_result(definition, result_message)
    except RoleFailedError:
        return None


def read_result[ResultT: ResultModel](
    definition: RoleDefinition[ResultT], result_message: ResultMessage
) -> ResultT:
    """Checks the role's result against its result schema (TR-1), then whether it
    aborts the role's job."""
    result = schema_result(definition, result_message)
    reason = definition.aborts_job(result)
    if reason is not None:
        raise RoleFailedError(reason)
    return result


def schema_result[ResultT: ResultModel](
    definition: RoleDefinition[ResultT], result_message: ResultMessage
) -> ResultT:
    """The role's result, checked against its result schema (TR-1)."""
    name = definition.name
    if result_message.subtype == "error_max_turns":
        # Meets FR-81.
        message = f"The {name} reached its turn cap of {definition.turn_cap} turns."
        raise RoleFailedError(message)
    if result_message.is_error or result_message.subtype != "success":
        message = f"The {name} stopped with an error: {error_text(result_message)}"
        raise RoleFailedError(message)
    # The SDK reports success with no structured output when the role ends without
    # ever making a valid structured-output call. It nudges the role once to make
    # one, and the role can ignore the nudge. So success alone isn't a result.
    if result_message.structured_output is None:
        message = f"The {name} ended without handing back a result."
        raise RoleFailedError(message)
    try:
        return definition.result_model.model_validate(result_message.structured_output)
    except ValidationError as error:
        message = f"The {name}'s result doesn't fit its result schema: {error}"
        raise RoleFailedError(message) from error


def error_text(result_message: ResultMessage) -> str:
    if result_message.errors:
        return "; ".join(result_message.errors)
    # An API failure arrives with the subtype "success", no errors, and the text in
    # the result.
    if result_message.result and result_message.result.strip():
        return result_message.result.strip()
    return result_message.subtype
