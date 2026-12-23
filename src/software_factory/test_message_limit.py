"""Tests of how big a message from Claude Code can be, with a stand-in for the Claude
Code program, so the Agent SDK's own code reads each message and applies the limit."""

import asyncio
import base64
import json
import sys
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import query

from software_factory.fake_role_users import fake_role_users
from software_factory.roles.fake_agent_sdk import result_message
from software_factory.roles.implementer import IMPLEMENTER, ImplementerResult
from software_factory.roles.role_result import RoleFailedError
from software_factory.roles.run import RoleRunner
from software_factory.test_message_limit_setting import (
    IMPLEMENTER_RESULT,
    config_with_limit,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage
    from software_factory.roles.run import RoleOutcome

# The message limit the tests set.
LIMIT = 50_000
# In the error the Agent SDK ends a session with when a message is over its limit.
REFUSED = "exceeded maximum buffer size"
SESSION = "11111111-2222-3333-4444-555555555555"
PROJECT_KEY = "-work-copy"

# Answers the Agent SDK's control requests, and prints the messages in the file beside
# it once it gets the prompt, as Claude Code prints a session's messages.
STAND_IN = """\
#!{python}
import json
import pathlib
import sys

for line in sys.stdin:
    request = json.loads(line)
    if request["type"] == "control_request":
        response = {{
            "subtype": "success",
            "request_id": request["request_id"],
            "response": {{}},
        }}
        print(json.dumps({{"type": "control_response", "response": response}}))
        sys.stdout.flush()
    elif request["type"] == "user":
        messages = pathlib.Path(__file__).with_name("messages.jsonl")
        sys.stdout.write(messages.read_text())
        break
"""


@dataclass(frozen=True)
class StandInQuery:
    """The Agent SDK's `query`, which starts the stand-in in place of Claude Code."""

    program: Path

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        return query(prompt=prompt, options=replace(options, cli_path=self.program))


def claude_code_sending(folder: Path, *messages: RawMessage) -> StandInQuery:
    """A `query` whose Claude Code is a stand-in, in the new folder `folder`, that
    sends `messages`."""
    folder.mkdir()
    lines = "".join(json.dumps(message) + "\n" for message in messages)
    (folder / "messages.jsonl").write_text(lines)
    program = folder / "claude"
    program.write_text(STAND_IN.format(python=sys.executable))
    program.chmod(0o755)
    return StandInQuery(program)


def picture_line(name: str, size: int) -> JsonValue:
    """The transcript line of a step that read a picture of `size` bytes, which holds
    the picture twice."""
    picture = base64.b64encode(bytes(size)).decode()
    source: JsonValue = {"type": "base64", "media_type": "image/png", "data": picture}
    return {
        "type": "user",
        "uuid": name,
        "sessionId": SESSION,
        "message": {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": f"toolu_{name}",
                    "content": [{"type": "image", "source": source}],
                }
            ],
        },
        "toolUseResult": {"type": "image", "file": {"base64": picture}},
    }


def implementer_done() -> RawMessage:
    return result_message(structured_output=IMPLEMENTER_RESULT, session_id=SESSION)


def start_implementer(
    tmp_path: Path, claude_code: StandInQuery
) -> RoleOutcome[ImplementerResult]:
    runner = RoleRunner(claude_code, transcripts=tmp_path / "run")
    user = fake_role_users(tmp_path / "homes").implementer
    return asyncio.run(runner.start(IMPLEMENTER, "Do the work.", tmp_path, user))


def two_pictures(transcript: Path, size: int) -> RawMessage:
    """The message that holds a turn's reads of two pictures of `size` bytes each, for
    the session's own `transcript`."""
    return {
        "type": "transcript_mirror",
        "filePath": str(transcript),
        "entries": [
            picture_line("first-picture", size),
            picture_line("second-picture", size),
        ],
    }


def test_message_limit_applies_to_a_turn_that_reads_two_pictures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = config_with_limit(tmp_path, LIMIT)
    monkeypatch.setattr("software_factory.config.CONFIG_FILE", config)
    home = fake_role_users(tmp_path / "homes").implementer.home
    projects = home / ".claude" / "projects" / PROJECT_KEY
    projects.mkdir(parents=True)
    under = two_pictures(projects / f"{SESSION}.jsonl", LIMIT // 8)
    over = two_pictures(projects / f"{SESSION}.jsonl", LIMIT // 4)
    # One picture alone is under the limit in both.
    assert len(json.dumps(under)) < LIMIT < len(json.dumps(over)) < LIMIT * 2

    outcome = start_implementer(
        tmp_path, claude_code_sending(tmp_path / "under", under, implementer_done())
    )

    transcript = tmp_path / "run" / PROJECT_KEY / f"{SESSION}.jsonl"
    # TR-741-1.
    assert outcome.result == ImplementerResult.model_validate(IMPLEMENTER_RESULT)
    # FR-40.
    assert [
        json.loads(line)["uuid"] for line in transcript.read_text().splitlines()
    ] == ["first-picture", "second-picture"]

    # TR-741-1.
    with pytest.raises(RoleFailedError, match=REFUSED):
        start_implementer(
            tmp_path, claude_code_sending(tmp_path / "over", over, implementer_done())
        )
