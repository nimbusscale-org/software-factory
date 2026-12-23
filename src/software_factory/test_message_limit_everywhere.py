"""Test that every kind of session the factory starts refuses a message over the message
limit, with a stand-in for the Claude Code program."""

import asyncio
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.conftest import commit_file, run_git
from software_factory.evals.case import load_case
from software_factory.evals.eval_run import EvalServices
from software_factory.evals.graders import RoleGrader
from software_factory.evals.judge import judge_grader
from software_factory.evals.skill_run import case_skill_run, run_skill_once
from software_factory.evals.test_eval_run import FakeJudges
from software_factory.evals.test_skill_run import write_limits_case
from software_factory.fake_role_users import fake_role_users
from software_factory.loop.comment_check import CommentCheckError, check_comments
from software_factory.loop.fake_comment_check import NO_FLAG
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.role_result import RoleFailedError
from software_factory.test_message_limit import (
    LIMIT,
    REFUSED,
    SESSION,
    claude_code_sending,
    implementer_done,
    start_implementer,
)
from software_factory.test_message_limit_setting import (
    IMPLEMENTER_RESULT,
    VERDICT,
    PlacesReached,
    config_with_limit,
    places_that_make_options,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    import pytest

    from software_factory.roles.fake_agent_sdk import RawMessage
    from software_factory.test_message_limit import StandInQuery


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


def role_error(folder: Path, claude_code: StandInQuery) -> str | None:
    try:
        start_implementer(folder, claude_code)
    except RoleFailedError as error:
        return str(error)
    return None


def skill_run_error(folder: Path, claude_code: StandInQuery) -> str | None:
    services = EvalServices(
        role_query=FakeQuery([]),
        judge_query=FakeJudges({"limit": ["pass"] * 3}),
        session_query=claude_code,
        transcripts=folder / "transcripts",
        role_users=fake_role_users(folder / "homes"),
    )
    case = load_case(write_limits_case(folder))
    skill_run = case_skill_run(case, 1, ablation=False)
    return asyncio.run(run_skill_once(skill_run, services)).session_error


def judge_error(_: Path, claude_code: StandInQuery) -> str | None:
    grader = RoleGrader(file="01-tiles.md", statement="The result names the tiles.")
    judged = asyncio.run(judge_grader(claude_code, grader, IMPLEMENTER_RESULT))
    failed = [judge.reason for judge in judged.record.judges if judge.verdict == "fail"]
    return " ".join(failed) or None


def comment_check_error(folder: Path, claude_code: StandInQuery) -> str | None:
    repo = folder / "repo"
    repo.mkdir()
    run_git("init", "--quiet", cwd=repo)
    base = commit_file(repo, "README", "A shop.\n")
    code = "# The checkout calls this.\ndef total(prices):\n    return sum(prices)\n"
    head = commit_file(repo, "prices.py", code)
    try:
        asyncio.run(check_comments(claude_code, repo, base, head))
    except CommentCheckError as error:
        return str(error)
    return None


@dataclass(frozen=True)
class SessionKind:
    # The last message of a session of this kind that ends well.
    done: RawMessage
    # Starts a session of this kind with the `query` it's given, and hands back the
    # error the session ended with, or None when it ended well.
    error: Callable[[Path, StandInQuery], str | None]


SESSION_KINDS = {
    "role": SessionKind(implementer_done(), role_error),
    "skill run": SessionKind(result_message(), skill_run_error),
    "judge": SessionKind(result_message(structured_output=VERDICT), judge_error),
    "comment check": SessionKind(
        result_message(structured_output=NO_FLAG), comment_check_error
    ),
}


def errors_after_message(folder: Path, size: int) -> dict[str, str | None]:
    """The error a session of each kind ends with when Claude Code sends it a message of
    `size` bytes, by the kind's name."""
    errors: dict[str, str | None] = {}
    for name, kind in SESSION_KINDS.items():
        kind_folder = folder / name.replace(" ", "-")
        kind_folder.mkdir(parents=True)
        claude_code = claude_code_sending(
            kind_folder / "claude-code", message_of_size(size), kind.done
        )
        errors[name] = kind.error(kind_folder, claude_code)
    return errors


def test_every_session_refuses_only_a_message_over_the_message_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = config_with_limit(tmp_path, LIMIT)
    monkeypatch.setattr("software_factory.config.CONFIG_FILE", config)
    reached = PlacesReached()
    reached.watch(monkeypatch)

    under = errors_after_message(tmp_path / "under", LIMIT - 1)
    over = errors_after_message(tmp_path / "over", LIMIT + 1)

    # TR-741-1.
    assert under == dict.fromkeys(SESSION_KINDS)
    assert {name: REFUSED in (error or "") for name, error in over.items()} == (
        dict.fromkeys(SESSION_KINDS, True)
    )
    # TR-741-1: the sessions above come from every place that makes a session's
    # options. For a place added later, add its kind of session to SESSION_KINDS.
    assert reached.places == places_that_make_options()
