import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.agent_list import AgentListEntry
from software_factory.roles.fake_agent_sdk import FakeQuery, RawMessage, result_message
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pydantic import JsonValue

IMPLEMENTER_RESULT: dict[str, JsonValue] = {
    "status": "done",
    "reason": "`make check` passed.",
    "summary": "Adds the trip length check.",
    "declined": [],
    "disagreements": [],
    "decisions": [],
    "missing_reasons": [],
    "wrong_acceptance_tests": [],
    "unmet_criteria": [],
    "protected_files": [],
    "how_fixed": "",
    "commit_message": "Check the trip length",
}


def reply(message_id: str, parent_tool_use_id: str | None = None) -> RawMessage:
    """One message of a reply from the model, with Claude Code's fields."""
    return {
        "type": "assistant",
        "message": {
            "model": "claude-opus-5-6",
            "id": message_id,
            "type": "message",
            "role": "assistant",
            "content": [{"type": "text", "text": "Reading the code."}],
        },
        "parent_tool_use_id": parent_tool_use_id,
        "session_id": "s-1",
    }


def test_lists_the_replies_its_turn_cap_counts(tmp_path: Path) -> None:
    agent_list = tmp_path / "agents.jsonl"
    messages = [
        reply("msg_1"),
        reply("msg_1"),
        reply("msg_2"),
        reply("msg_3", parent_tool_use_id="toolu_1"),
        result_message(structured_output=IMPLEMENTER_RESULT, num_turns=5),
    ]
    runner = RoleRunner(FakeQuery([messages]), agent_list=agent_list)

    asyncio.run(
        runner.start(
            IMPLEMENTER, "Do the work.", Path("/work/copy"), FAKE_ROLE_USERS.implementer
        )
    )

    (line,) = agent_list.read_text(encoding="utf-8").splitlines()
    entry = AgentListEntry.model_validate_json(line)
    # FR-46: the turns it took are its model's replies, not a subagent's, and two
    # messages with one ID are one reply.
    assert entry.replies == 2
