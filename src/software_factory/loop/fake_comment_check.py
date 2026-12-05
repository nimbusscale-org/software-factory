from typing import TYPE_CHECKING

from claude_agent_sdk import query

from software_factory.roles.fake_agent_sdk import ReplayTransport, result_message

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

NO_FLAG: JsonValue = {
    "rest_of_system": {"breaks": False, "words": ""},
    "spec_items": {"breaks": False, "words": ""},
}


def flagging_no_comment(
    *, prompt: str, options: ClaudeAgentOptions
) -> AsyncIterator[Message]:
    """A call of the comment check that flags no comment."""
    transport = ReplayTransport([result_message(structured_output=NO_FLAG)])
    return query(prompt=prompt, options=options, transport=transport)
