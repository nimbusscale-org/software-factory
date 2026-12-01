import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import ClaudeAgentOptions, Message, ResultMessage

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.agent_list import AgentListEntry
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

WORKING_COPY = Path("/work/copy")
USER = FAKE_ROLE_USERS.implementer


@dataclass
class HangingQuery:
    """Hands back `messages`, then hangs until it's stopped."""

    messages: list[Message]
    # Set once the caller has read every message, since it asks for the next one only
    # then.
    read: asyncio.Event = field(default_factory=asyncio.Event)
    prompts: list[str] = field(default_factory=list)
    options: list[ClaudeAgentOptions] = field(default_factory=list)

    async def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        self.prompts.append(prompt)
        self.options.append(options)
        for message in self.messages:
            yield message
        self.read.set()
        await asyncio.Event().wait()


def stop_after_reading(fake: HangingQuery, agent_list: Path) -> AgentListEntry:
    """Stops the implementer once the runner has read every message it sent.

    Hands back its entry.
    """
    runner = RoleRunner(fake, agent_list)

    async def stop() -> None:
        task = asyncio.create_task(
            runner.start(IMPLEMENTER, "Do it.", WORKING_COPY, USER)
        )
        await fake.read.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(stop())
    [line] = agent_list.read_text().splitlines()
    return AgentListEntry.model_validate_json(line)


def test_role_stopped_after_its_result_is_listed_by_its_result(tmp_path: Path) -> None:
    result = ResultMessage(
        subtype="success",
        duration_ms=1000,
        duration_api_ms=900,
        is_error=False,
        num_turns=3,
        session_id="s-1",
        structured_output={"summary": "Adds the tiles."},
    )

    entry = stop_after_reading(HangingQuery([result]), tmp_path / "agents.jsonl")

    # Bug: a role stopped after it sent its result was listed with no session.
    assert (entry.ended, entry.session_id, entry.turns) == ("success", "s-1", 3)


def test_role_stopped_before_its_result_is_listed_as_stopped(tmp_path: Path) -> None:
    entry = stop_after_reading(HangingQuery([]), tmp_path / "agents.jsonl")

    # FR-46.
    assert (entry.agent, entry.ended) == ("implementer", "stopped_by_workflow")
