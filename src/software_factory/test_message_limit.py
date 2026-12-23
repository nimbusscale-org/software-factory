"""Tests of how big a message from Claude Code can be, with a stand-in for the Claude
Code program, so the Agent SDK's own code reads each message and applies the limit."""

import asyncio
import base64
import json
import sys
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from claude_agent_sdk import query

from software_factory.conftest import commit_file, run_git
from software_factory.evals.case import load_case
from software_factory.evals.eval_run import EvalServices
from software_factory.evals.graders import RoleGrader
from software_factory.evals.judge import judge_grader
from software_factory.evals.skill_run import case_skill_run, run_skill_once
from software_factory.evals.test_eval_run import FakeJudges
from software_factory.evals.test_skill_run import write_limits_case
from software_factory.fake_role_users import fake_role_users
from software_factory.loop.comment_check import check_comments
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.implementer import IMPLEMENTER, ImplementerResult
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage
    from software_factory.roles.run import RoleOutcome

ONE_MB = 1_048_576
TEN_MB = 10_485_760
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
    "commit_message": "Add the tiles",
}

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


def message_of_size(size: int) -> RawMessage:
    """A message from Claude Code that takes `size` bytes as a line of its output."""

    def saying(text: str) -> RawMessage:
        return {
            "type": "assistant",
            "message": {
                "model": "claude-opus-5-6",
                "role": "assistant",
                "content": [{"type": "text", "text": text}],
            },
            "parent_tool_use_id": None,
            "session_id": SESSION,
        }

    return saying("x" * (size - len(json.dumps(saying("")))))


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


def test_session_goes_on_after_a_turn_that_reads_two_pictures(tmp_path: Path) -> None:
    home = fake_role_users(tmp_path / "homes").implementer.home
    projects = home / ".claude" / "projects" / PROJECT_KEY
    projects.mkdir(parents=True)
    pictures: RawMessage = {
        "type": "transcript_mirror",
        "filePath": str(projects / f"{SESSION}.jsonl"),
        "entries": [
            picture_line("first-picture", 305_000),
            picture_line("second-picture", 229_000),
        ],
    }
    assert len(json.dumps(pictures)) > ONE_MB
    claude_code = claude_code_sending(
        tmp_path / "claude-code", pictures, implementer_done()
    )

    outcome = start_implementer(tmp_path, claude_code)

    transcript = tmp_path / "run" / PROJECT_KEY / f"{SESSION}.jsonl"
    # TR-734-1. Bug: a role that read two pictures in one turn ended its run, since the
    # message that held them was over the Agent SDK's own limit of 1 MB.
    assert outcome.result == ImplementerResult.model_validate(IMPLEMENTER_RESULT)
    # FR-40.
    assert [
        json.loads(line)["uuid"] for line in transcript.read_text().splitlines()
    ] == ["first-picture", "second-picture"]


def test_role_takes_a_message_of_10_mb(tmp_path: Path) -> None:
    claude_code = claude_code_sending(
        tmp_path / "claude-code", message_of_size(TEN_MB), implementer_done()
    )

    outcome = start_implementer(tmp_path, claude_code)

    # TR-734-1.
    assert outcome.result == ImplementerResult.model_validate(IMPLEMENTER_RESULT)


def test_skill_run_takes_a_message_of_10_mb(tmp_path: Path) -> None:
    claude_code = claude_code_sending(
        tmp_path / "claude-code", message_of_size(TEN_MB), result_message()
    )
    services = EvalServices(
        role_query=FakeQuery([]),
        judge_query=FakeJudges({"limit": ["pass"] * 3}),
        session_query=claude_code,
        transcripts=tmp_path / "transcripts",
        role_users=fake_role_users(tmp_path / "homes"),
    )
    case = load_case(write_limits_case(tmp_path))

    record = asyncio.run(
        run_skill_once(case_skill_run(case, 1, ablation=False), services)
    )

    # TR-734-1.
    assert record.session_error is None


def test_judge_takes_a_message_of_10_mb(tmp_path: Path) -> None:
    verdict: JsonValue = {"verdict": "pass", "reason": "The result says so."}
    claude_code = claude_code_sending(
        tmp_path / "claude-code",
        message_of_size(TEN_MB),
        result_message(structured_output=verdict),
    )
    grader = RoleGrader(file="01-tiles.md", statement="The result names the tiles.")

    judged = asyncio.run(judge_grader(claude_code, grader, IMPLEMENTER_RESULT))

    # TR-734-1.
    assert [judge.reason for judge in judged.record.judges] == [
        "The result says so."
    ] * 3


def test_comment_check_takes_a_message_of_10_mb(tmp_path: Path) -> None:
    answer: JsonValue = {
        "rest_of_system": {"breaks": True, "words": "The checkout calls this"},
        "spec_items": {"breaks": False, "words": ""},
    }
    claude_code = claude_code_sending(
        tmp_path / "claude-code",
        message_of_size(TEN_MB),
        result_message(structured_output=answer),
    )
    repo = tmp_path / "repo"
    repo.mkdir()
    run_git("init", "--quiet", cwd=repo)
    base = commit_file(repo, "README", "A shop.\n")
    code = "# The checkout calls this.\ndef total(prices):\n    return sum(prices)\n"
    head = commit_file(repo, "prices.py", code)

    flagged = asyncio.run(check_comments(claude_code, repo, base, head))

    # TR-734-1.
    assert [comment.path for comment in flagged] == ["prices.py"]
