"""A fake Agent SDK for tests: the real `query`, over a transport that replays messages.

The SDK's own code then parses each message and handles errors, as it does with Claude
Code.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import anyio
from claude_agent_sdk import ClaudeAgentOptions, Message, ProcessError, Transport, query

from software_factory.roles.decision_reviewer import (
    DECISION_REVIEWER,
    decision_reviewer,
)
from software_factory.roles.doc_reviewer import DOC_REVIEWER, doc_reviewer
from software_factory.roles.fact_checker import FACT_CHECKER, fact_checker_prompt
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fix_validator import FIX_VALIDATOR, fix_validator_prompt
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.plan_reviewer import PLAN_REVIEWER, plan_reviewer_prompt
from software_factory.roles.planner import PLANNER, planner_prompt
from software_factory.roles.quality_reviewer import (
    QUALITY_REVIEWER,
    UNCOMMITTED_CHANGES,
    quality_reviewer,
)

if TYPE_CHECKING:
    import asyncio
    from collections.abc import AsyncIterator, Callable

    from pydantic import JsonValue

SAVED_RESPONSES = Path(__file__).parent / "saved_responses"

type RawMessage = dict[str, JsonValue]

# What a role does in one call: it can change the files in the folder it runs in, then
# it hands back the messages Claude Code would send.
type Turn = Callable[[Path], list[RawMessage]]


def saved_response(name: str) -> list[RawMessage]:
    """The messages in a saved response from Claude Code, one JSON object a line."""
    text = (SAVED_RESPONSES / f"{name}.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def result_message(**fields: JsonValue) -> RawMessage:
    """A result message, with the fields Claude Code always sends, and `fields`."""
    message: RawMessage = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "duration_ms": 1000,
        "duration_api_ms": 900,
        "num_turns": 2,
        "session_id": "11111111-2222-3333-4444-555555555555",
        "result": "",
    }
    message.update(fields)
    return message


@dataclass(frozen=True)
class Timing:
    """When a replayed role sends its messages, and whether it ever ends."""

    # Set when the role gets its prompt.
    started: asyncio.Event | None = None
    # Waited for before the role sends its messages.
    waits_for: asyncio.Event | None = None
    # Set once the role's caller has read all its messages.
    ended: asyncio.Event | None = None
    # A role that hangs sends its messages and never ends, until it's stopped.
    hangs: bool = False


# A role that gets its prompt, sends its messages at once, and ends.
AT_ONCE = Timing()


class ReplayTransport(Transport):
    def __init__(
        self, messages: list[RawMessage], exit_code: int = 0, timing: Timing = AT_ONCE
    ) -> None:
        self._messages = messages
        self._exit_code = exit_code
        self._timing = timing
        self._send, self._receive = anyio.create_memory_object_stream[RawMessage](100)

    async def connect(self) -> None:
        pass

    async def write(self, data: str) -> None:
        request = json.loads(data)
        if request.get("type") == "control_request":
            response: RawMessage = {
                "type": "control_response",
                "response": {
                    "subtype": "success",
                    "request_id": request["request_id"],
                    "response": {},
                },
            }
            await self._send.send(response)
        elif request.get("type") == "user":
            if self._timing.started is not None:
                self._timing.started.set()
            if self._timing.waits_for is not None:
                await self._timing.waits_for.wait()
            for message in self._messages:
                await self._send.send(message)
            if not self._timing.hangs:
                await self._send.aclose()

    async def read_messages(self) -> AsyncIterator[RawMessage]:
        async for message in self._receive:
            yield message
        last = self._messages[-1] if self._messages else {}
        # Claude Code exits with 1 after an error result.
        exit_code = 1 if last.get("is_error") is True else self._exit_code
        if exit_code != 0:
            error = f"Command failed with exit code {exit_code}"
            raise ProcessError(error, exit_code=exit_code)

    async def close(self) -> None:
        await self._send.aclose()

    def is_ready(self) -> bool:
        return True

    async def end_input(self) -> None:
        pass


@dataclass
class FakeQuery:
    """Replays one list of messages for each call, and keeps each call's options."""

    responses: list[list[RawMessage]]
    options: list[ClaudeAgentOptions] = field(default_factory=list)

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        self.options.append(options)
        transport = ReplayTransport(self.responses.pop(0))
        return query(prompt=prompt, options=options, transport=transport)


async def read_to_the_end(
    messages: AsyncIterator[Message], ended: asyncio.Event | None
) -> AsyncIterator[Message]:
    async for message in messages:
        yield message
    if ended is not None:
        ended.set()


def shared_start(first: str, second: str) -> str:
    """The longest text that both `first` and `second` start with."""
    pairs = zip(first, second, strict=False)
    differ = (place for place, (a, b) in enumerate(pairs) if a != b)
    return first[: next(differ, min(len(first), len(second)))]


def role_name(options: ClaudeAgentOptions) -> str:
    """The name of the one role whose prompt's start the options' system prompt
    starts with.

    A role's start is the text that every version of its prompt a run builds starts
    with, so a section a run adds doesn't hide the role.
    """
    starts = (
        (IMPLEMENTER.name, IMPLEMENTER.prompt),
        (QUALITY_REVIEWER, quality_reviewer(UNCOMMITTED_CHANGES).prompt),
        (
            DOC_REVIEWER,
            # The text both versions start with, so a prompt with the sub-issue
            # section (TD-69) and one without it both match. When the section comes
            # before the text that sets this prompt apart from the other roles',
            # this start matches another role's prompt too, and the check below
            # raises.
            shared_start(
                doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False).prompt,
                doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=True).prompt,
            ),
        ),
        (FACT_CHECKER, fact_checker_prompt()),
        (FIX_VALIDATOR, fix_validator_prompt()),
        (
            DECISION_REVIEWER,
            decision_reviewer(UNCOMMITTED_CHANGES, fake_issue_tool(())).prompt,
        ),
        (PLANNER, planner_prompt()),
        (PLAN_REVIEWER, plan_reviewer_prompt()),
    )
    system_prompt = options.system_prompt
    append = system_prompt.get("append") if isinstance(system_prompt, dict) else None
    names = [name for name, start in starts if str(append).startswith(start)]
    if not names:
        message = "The options' system prompt starts with no role's prompt."
        raise ValueError(message)
    # A first match would quietly pick the wrong role when one role's start is also
    # the start of another role's prompt.
    if len(names) > 1:
        message = (
            "The options' system prompt starts with the prompt of more than one role:"
            f" {', '.join(names)}."
        )
        raise ValueError(message)
    return names[0]


@dataclass(frozen=True)
class RoleTurn:
    """A turn only a call for one role plays, by the role's name."""

    role: str
    play: Turn
    timing: Timing = AT_ONCE


@dataclass(frozen=True)
class Call:
    role: str
    prompt: str
    options: ClaudeAgentOptions


@dataclass
class ScriptedQuery:
    """Plays one turn for each call, and keeps each call.

    Each call plays the first turn left for the call's role. So the order of the turns
    only matters among one role's, and roles the workflow runs at the same time can
    call in any order.
    """

    turns: list[RoleTurn]
    calls: list[Call] = field(default_factory=list)

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        role = role_name(options)
        self.calls.append(Call(role, prompt, options))
        if options.cwd is None:
            message = "A role runs in a folder of its own, so it needs a cwd."
            raise ValueError(message)
        place = next((p for p, t in enumerate(self.turns) if t.role == role), None)
        if place is None:
            message = f"No turn is left for the {role}."
            raise ValueError(message)
        turn = self.turns.pop(place)
        transport = ReplayTransport(turn.play(Path(options.cwd)), timing=turn.timing)
        messages = query(prompt=prompt, options=options, transport=transport)
        return read_to_the_end(messages, turn.timing.ended)

    def prompts_of(self, role: str) -> list[str]:
        return [call.prompt for call in self.calls if call.role == role]

    def options_of(self, role: str) -> list[ClaudeAgentOptions]:
        return [call.options for call in self.calls if call.role == role]
