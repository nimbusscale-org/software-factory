"""Tests of how the role runner starts a role as its user, and keeps the role's
transcript in the run folder, with the fake role users."""

import asyncio
import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest

from software_factory.fake_role_users import fake_role_users
from software_factory.role_users import CLAUDE_AS_ROLE
from software_factory.roles.fake_agent_sdk import FakeQuery, RawMessage, result_message
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import RoleRunner
from software_factory.roles.transcripts import TranscriptError

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import (
        ClaudeAgentOptions,
        Message,
        SessionKey,
        SessionStoreEntry,
    )
    from pydantic import JsonValue

    from software_factory.role_users import RoleUser

SESSION = "11111111-2222-3333-4444-555555555555"
PROJECT_KEY = "-work-copy"

IMPLEMENTER_RESULT: dict[str, JsonValue] = {
    "status": "done",
    "reason": "`make check` passed.",
    "summary": "Adds the tiles.",
    "declined": [],
    "disagreements": [],
    "decisions": [],
    "missing_reasons": [],
    "wrong_acceptance_tests": [],
    "unmet_criteria": [],
    "protected_files": [],
    "how_fixed": "",
    "commit_message": "Add the tiles",
}


def transcript_lines(
    user: RoleUser, subpath: str, lines: list[JsonValue]
) -> RawMessage:
    """The message the Agent SDK gets when the role's Claude Code writes `lines` to
    the transcript file at `subpath`, in the folder of the role's project, which it
    makes."""
    projects = user.home / ".claude" / "projects" / PROJECT_KEY
    projects.mkdir(parents=True, exist_ok=True)
    return {
        "type": "transcript_mirror",
        "filePath": str(projects / subpath),
        "entries": lines,
    }


def line(text: str) -> JsonValue:
    return {"type": "user", "uuid": text, "sessionId": SESSION, "text": text}


def done() -> RawMessage:
    return result_message(structured_output=IMPLEMENTER_RESULT, session_id=SESSION)


def test_role_starts_through_the_script_that_switches_users(tmp_path: Path) -> None:
    user = fake_role_users(tmp_path / "homes").implementer
    fake = FakeQuery([[done()]])

    asyncio.run(
        RoleRunner(fake, transcripts=tmp_path / "run").start(
            IMPLEMENTER, "Do the work.", tmp_path, user
        )
    )

    [options] = fake.options
    # TD-32.
    assert options.cli_path == CLAUDE_AS_ROLE
    assert options.env["FACTORY_ROLE_USER"] == "implementer"
    # AD-7.
    assert options.env["GH_TOKEN"] == ""


def test_each_transcript_line_is_in_the_run_folder_as_the_role_writes_it(
    tmp_path: Path,
) -> None:
    user = fake_role_users(tmp_path / "homes").implementer
    run_folder = tmp_path / "run"
    session_file = f"{SESSION}.jsonl"
    subagent_file = f"{SESSION}/subagents/agent-1.jsonl"
    fake = FakeQuery(
        [
            [
                transcript_lines(user, session_file, [line("first")]),
                transcript_lines(user, subagent_file, [line("in a subagent")]),
                transcript_lines(user, session_file, [line("second")]),
                done(),
            ],
            [transcript_lines(user, session_file, [line("resumed")]), done()],
        ]
    )
    runner = RoleRunner(fake, transcripts=run_folder)

    async def start_and_resume() -> None:
        outcome = await runner.start(IMPLEMENTER, "Do the work.", tmp_path, user)
        await runner.resume(outcome, IMPLEMENTER, "Findings: F1.", tmp_path)

    asyncio.run(start_and_resume())

    [options, _] = fake.options
    transcript = run_folder / PROJECT_KEY / session_file
    subagent = run_folder / PROJECT_KEY / subagent_file
    # FR-40.
    assert options.session_store_flush == "eager"
    assert [
        json.loads(each)["text"] for each in transcript.read_text().splitlines()
    ] == [
        "first",
        "second",
        "resumed",
    ]
    assert json.loads(subagent.read_text())["text"] == "in a subagent"
    # FR-91.
    assert transcript.stat().st_mode & 0o777 == 0o600


def test_tool_results_are_copied_as_the_roles_user(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "as-role.log"
    monkeypatch.setenv("FAKE_AS_ROLE_LOG", str(log))
    user = fake_role_users(tmp_path / "homes").implementer
    tool_results = user.home / ".claude" / "projects" / PROJECT_KEY / SESSION
    (tool_results / "tool-results").mkdir(parents=True)
    (tool_results / "tool-results" / "make-check.txt").write_text("1 failed\n")
    run_folder = tmp_path / "run"
    fake = FakeQuery(
        [[transcript_lines(user, f"{SESSION}.jsonl", [line("ran make check")]), done()]]
    )

    asyncio.run(
        RoleRunner(fake, transcripts=run_folder).start(
            IMPLEMENTER, "Do the work.", tmp_path, user
        )
    )

    copied = run_folder / PROJECT_KEY / SESSION / "tool-results" / "make-check.txt"
    # FR-40.
    assert copied.read_text() == "1 failed\n"
    # TD-32: only the role's user can read its home folder.
    [ran] = log.read_text().splitlines()
    assert ran.startswith("implementer\ttar ")


def test_session_with_no_tool_results_copies_none(tmp_path: Path) -> None:
    user = fake_role_users(tmp_path / "homes").implementer
    run_folder = tmp_path / "run"
    fake = FakeQuery(
        [[transcript_lines(user, f"{SESSION}.jsonl", [line("short output")]), done()]]
    )

    asyncio.run(
        RoleRunner(fake, transcripts=run_folder).start(
            IMPLEMENTER, "Do the work.", tmp_path, user
        )
    )

    # FR-40.
    assert [path.name for path in (run_folder / PROJECT_KEY).iterdir()] == [
        f"{SESSION}.jsonl"
    ]


def test_transcript_that_cant_be_written_ends_the_job(tmp_path: Path) -> None:
    user = fake_role_users(tmp_path / "homes").implementer
    run_folder = tmp_path / "run"
    run_folder.write_text("A file where the folder goes.\n")
    fake = FakeQuery(
        [[transcript_lines(user, f"{SESSION}.jsonl", [line("lost")]), done()]]
    )

    # FR-40: the run doesn't go on without the line.
    with pytest.raises(TranscriptError, match="couldn't be written"):
        asyncio.run(
            RoleRunner(fake, transcripts=run_folder).start(
                IMPLEMENTER, "Do the work.", tmp_path, user
            )
        )


@dataclass
class StoppedMidSession:
    """Writes one line of the session's transcript to the session store, as the Agent
    SDK does, then hangs until it's stopped."""

    wrote: asyncio.Event = field(default_factory=asyncio.Event)

    async def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        store = options.session_store
        assert store is not None
        key: SessionKey = {"project_key": PROJECT_KEY, "session_id": SESSION}
        entry: SessionStoreEntry = {"type": "user", "uuid": prompt}
        await store.append(key, [entry])
        self.wrote.set()
        await asyncio.Event().wait()
        messages: list[Message] = []
        for message in messages:
            yield message


def test_tool_results_of_a_stopped_session_are_copied(tmp_path: Path) -> None:
    user = fake_role_users(tmp_path / "homes").implementer
    tool_results = user.home / ".claude" / "projects" / PROJECT_KEY / SESSION
    (tool_results / "tool-results").mkdir(parents=True)
    (tool_results / "tool-results" / "make-check.txt").write_text("1 failed\n")
    run_folder = tmp_path / "run"
    fake = StoppedMidSession()

    async def stop() -> None:
        task = asyncio.create_task(
            RoleRunner(fake, transcripts=run_folder).start(
                IMPLEMENTER, "Do the work.", tmp_path, user
            )
        )
        await fake.wrote.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(stop())

    copied = run_folder / PROJECT_KEY / SESSION / "tool-results" / "make-check.txt"
    # FR-40: a session the workflow stops keeps its long tool outputs too.
    assert copied.read_text() == "1 failed\n"
