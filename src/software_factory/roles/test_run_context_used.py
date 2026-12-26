"""Tests of the context an agent used, as the run folder's list of agents gives it."""

import asyncio
import json
from pathlib import Path
from typing import TYPE_CHECKING

from claude_agent_sdk import AssistantMessage

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.fake_agent_sdk import FakeQuery, RawMessage, result_message
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import RoleRunner
from software_factory.roles.test_run_replies import IMPLEMENTER_RESULT, reply
from software_factory.roles.test_run_stopped import HangingQuery, stop_after_reading

if TYPE_CHECKING:
    from pydantic import JsonValue


def usage(fresh: int, cache_read: int, cache_write: int) -> dict[str, JsonValue]:
    """The use of tokens Claude Code gives with a reply. Its output is larger than any
    input here, so a count that takes it in stands out."""
    return {
        "input_tokens": fresh,
        "cache_read_input_tokens": cache_read,
        "cache_creation_input_tokens": cache_write,
        "output_tokens": 50_000,
    }


def reply_using(
    message_id: str, tokens: dict[str, JsonValue], subagent_of: str | None = None
) -> RawMessage:
    sent = reply(message_id, parent_tool_use_id=subagent_of)
    message = sent["message"]
    assert isinstance(message, dict)
    message["usage"] = tokens
    return sent


def test_lists_the_largest_input_of_the_agents_own_replies(tmp_path: Path) -> None:
    agent_list = tmp_path / "agents.jsonl"
    messages = [
        reply_using("msg_1", usage(10, 0, 900)),
        # Claude Code sends a reply with two blocks as two messages with one ID.
        reply_using("msg_2", usage(10, 2_000, 300)),
        reply_using("msg_2", usage(10, 2_000, 300)),
        reply_using("msg_3", usage(20, 9_000, 0), subagent_of="toolu_1"),
        # Smaller than the reply before it, as after Claude Code compacts the context.
        reply_using("msg_4", usage(10, 1_000, 200)),
        result_message(structured_output=IMPLEMENTER_RESULT),
    ]
    runner = RoleRunner(FakeQuery([messages]), agent_list=agent_list)

    asyncio.run(
        runner.start(
            IMPLEMENTER, "Do the work.", Path("/work/copy"), FAKE_ROLE_USERS.implementer
        )
    )

    [line] = agent_list.read_text(encoding="utf-8").splitlines()
    # FR-806-2.
    assert json.loads(line).get("context_used") == 2_310


def test_lists_the_context_of_an_agent_stopped_before_its_result(
    tmp_path: Path,
) -> None:
    agent_list = tmp_path / "agents.jsonl"
    sent = AssistantMessage(
        content=[],
        model="claude-opus-5-6",
        usage=usage(10, 2_000, 300),
        message_id="msg_1",
    )

    stop_after_reading(HangingQuery([sent]), agent_list)

    [line] = agent_list.read_text(encoding="utf-8").splitlines()
    # FR-806-2.
    assert json.loads(line).get("context_used") == 2_310
