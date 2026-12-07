from typing import TYPE_CHECKING

from claude_agent_sdk import query

from software_factory.roles.fake_agent_sdk import ReplayTransport, result_message

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue


def flags_no_comment(
    *, prompt: str, options: ClaudeAgentOptions
) -> AsyncIterator[Message]:
    """A call of the comment check that keeps both rules."""
    answer: JsonValue = {
        "rest_of_system": {"breaks": False, "words": ""},
        "spec_items": {"breaks": False, "words": ""},
    }
    message = result_message(structured_output=answer, total_cost_usd=0.01)
    return query(prompt=prompt, options=options, transport=ReplayTransport([message]))
