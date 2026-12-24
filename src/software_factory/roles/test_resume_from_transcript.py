"""Tests of how the role runner resumes a session whose files aren't in its SFE, from
the session's files in the run folder."""

import asyncio
import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from software_factory.fake_role_users import fake_role_users
from software_factory.roles.fake_agent_sdk import FakeQuery, RawMessage, result_message
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import (
    CARRY_ON,
    RESUMED_RUN_NOTICE,
    RoleOutcome,
    RoleRunner,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    import pytest
    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

SESSION = "11111111-2222-3333-4444-555555555555"
# The project key Claude Code gave the session in the SFE that stopped.
PROJECT_KEY = "-home-sfe-copies-working-copy-example-repo"
FIRST_MESSAGE = "Do the work."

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


def done() -> RawMessage:
    return result_message(structured_output=IMPLEMENTER_RESULT, session_id=SESSION)


@dataclass
class PromptsKept:
    """The fake Agent SDK, which also keeps each prompt it's given."""

    fake: FakeQuery
    prompts: list[str] = field(default_factory=list)

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        self.prompts.append(prompt)
        return self.fake(prompt=prompt, options=options)


def transcript_line(entry_type: str, content: JsonValue, uuid: str) -> str:
    """A line of a transcript, as Claude Code writes it."""
    entry: dict[str, JsonValue] = {
        "type": entry_type,
        "message": {"role": entry_type, "content": content},
        "uuid": uuid,
        "sessionId": SESSION,
    }
    return json.dumps(entry) + "\n"


# The session's transcript in the run folder: the job's message, and a reply, with no
# result after them, since the SFE stopped first.
TRANSCRIPT = transcript_line("user", FIRST_MESSAGE, "line-1") + transcript_line(
    "assistant", [{"type": "text", "text": "I'll add the tiles."}], "line-2"
)
SUBAGENT_TRANSCRIPT = transcript_line("user", "Find the tiles module.", "sub-1")
TOOL_RESULT = "1 failed\n"


def session_files_in(transcripts: Path) -> None:
    """Writes the session's files in the run folder's transcripts, as a run that
    stopped left them."""
    session = transcripts / PROJECT_KEY / SESSION
    (session / "subagents").mkdir(parents=True)
    (session / "tool-results").mkdir()
    (transcripts / PROJECT_KEY / f"{SESSION}.jsonl").write_text(TRANSCRIPT)
    (session / "subagents" / "agent-1.jsonl").write_text(SUBAGENT_TRANSCRIPT)
    (session / "tool-results" / "make-check.txt").write_text(TOOL_RESULT)


def test_session_from_another_sfe_is_resumed_from_its_transcript(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "as-role.log"
    monkeypatch.setenv("FAKE_AS_ROLE_LOG", str(log))
    user = fake_role_users(tmp_path / "homes").implementer
    transcripts = tmp_path / "run" / "transcripts"
    session_files_in(transcripts)
    query = PromptsKept(FakeQuery([[done()], [done()]]))
    runner = RoleRunner(query, transcripts=transcripts)
    result = IMPLEMENTER.result_model.model_validate(IMPLEMENTER_RESULT)
    outcome = RoleOutcome(result=result, session_id=SESSION, user=user)
    copy = tmp_path / "copy"
    copy.mkdir()

    async def resume_twice() -> None:
        resumed = await runner.resume(outcome, IMPLEMENTER, "Findings: R1-1.", copy)
        await runner.resume(resumed, IMPLEMENTER, "Failures: test_tiles.", copy)

    asyncio.run(resume_twice())

    # TD-381-3.
    [first_options, _] = query.fake.options
    assert first_options.resume == SESSION
    projects = user.home / ".claude" / "projects" / PROJECT_KEY
    assert (projects / f"{SESSION}.jsonl").read_text() == TRANSCRIPT
    session = projects / SESSION
    assert (session / "subagents" / "agent-1.jsonl").read_text() == SUBAGENT_TRANSCRIPT
    assert (session / "tool-results" / "make-check.txt").read_text() == TOOL_RESULT
    # TD-32: only the role's user can write in its home folder.
    assert any(
        ran.startswith("implementer\ttar ") for ran in log.read_text().splitlines()
    )
    # TR-381-4.
    first_prompt, second_prompt = query.prompts
    assert first_prompt.startswith(RESUMED_RUN_NOTICE)
    # TR-524-4.
    assert "Findings: R1-1." in first_prompt.removeprefix(RESUMED_RUN_NOTICE)
    assert CARRY_ON not in first_prompt
    # TR-381-4: a later resume in the same SFE gets no notice.
    assert second_prompt == "Failures: test_tiles."


def test_job_that_didnt_finish_carries_on_from_its_transcript(
    tmp_path: Path,
) -> None:
    user = fake_role_users(tmp_path / "homes").implementer
    transcripts = tmp_path / "run" / "transcripts"
    session_files_in(transcripts)
    query = PromptsKept(FakeQuery([[done()]]))
    runner = RoleRunner(query, transcripts=transcripts)
    copy = tmp_path / "copy"
    copy.mkdir()

    outcome = asyncio.run(
        runner.carry_on(IMPLEMENTER, FIRST_MESSAGE, copy, user, SESSION)
    )

    # TD-381-3.
    [options] = query.fake.options
    assert options.resume == SESSION
    assert options.env["FACTORY_ROLE_USER"] == "implementer"
    projects = user.home / ".claude" / "projects" / PROJECT_KEY
    assert (projects / f"{SESSION}.jsonl").read_text() == TRANSCRIPT
    assert outcome.result.commit_message == "Add the tiles"
    # TR-381-4.
    [prompt] = query.prompts
    assert prompt.startswith(RESUMED_RUN_NOTICE)
    # TR-524-3.
    assert CARRY_ON in prompt
    assert FIRST_MESSAGE not in prompt
