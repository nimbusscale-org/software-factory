import asyncio
import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from software_factory.fake_role_users import fake_role_users
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import CARRY_ON, RESUMED_RUN_NOTICE, RoleRunner

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

SESSION = "11111111-2222-3333-4444-555555555555"
PROJECT_KEY = "-home-sfe-copies-working-copy-example-repo"
JOB_MESSAGE = "Do the work."

DONE: dict[str, JsonValue] = {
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


@dataclass
class PromptsKept:
    fake: FakeQuery
    prompts: list[str] = field(default_factory=list)

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        self.prompts.append(prompt)
        return self.fake(prompt=prompt, options=options)


def line(entry_type: str, content: str) -> str:
    entry = {"type": entry_type, "message": {"role": entry_type, "content": content}}
    return json.dumps(entry) + "\n"


def carry_on_with(tmp_path: Path, transcript: str) -> tuple[str, str]:
    """Carries on the session whose transcript in the run folder is `transcript`, and
    hands back the prompt it got and the transcript put back in the role's home."""
    user = fake_role_users(tmp_path / "homes").implementer
    transcripts = tmp_path / "run" / "transcripts"
    (transcripts / PROJECT_KEY).mkdir(parents=True)
    (transcripts / PROJECT_KEY / f"{SESSION}.jsonl").write_text(transcript)
    done = result_message(structured_output=DONE, session_id=SESSION)
    query = PromptsKept(FakeQuery([[done]]))
    runner = RoleRunner(query, transcripts=transcripts)

    asyncio.run(runner.carry_on(IMPLEMENTER, JOB_MESSAGE, tmp_path, user, SESSION))

    [prompt] = query.prompts
    projects = user.home / ".claude" / "projects" / PROJECT_KEY
    return prompt, (projects / f"{SESSION}.jsonl").read_text()


def test_job_message_missing_from_the_transcript_is_given_again(
    tmp_path: Path,
) -> None:
    prompt, _ = carry_on_with(tmp_path, line("assistant", "Starting."))

    # TR-381-4.
    assert prompt.startswith(RESUMED_RUN_NOTICE)
    # TR-524-3.
    assert CARRY_ON in prompt
    assert prompt.endswith(JOB_MESSAGE)


def test_last_line_a_machine_stop_cut_off_is_left_out(tmp_path: Path) -> None:
    whole = line("user", JOB_MESSAGE)

    _, put_back = carry_on_with(tmp_path, whole + '{"type": "assist')

    # TD-381-3: a last line that a machine stop cut off isn't resumed from.
    assert put_back == whole


def test_job_message_given_after_the_notice_isnt_given_again(tmp_path: Path) -> None:
    given = line("user", f"{RESUMED_RUN_NOTICE}\n\n{JOB_MESSAGE}")

    prompt, _ = carry_on_with(tmp_path, given)

    # TR-524-3.
    assert prompt == f"{RESUMED_RUN_NOTICE}\n\n{CARRY_ON}"
