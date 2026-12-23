"""Test that each Claude Code session the factory starts gets the message limit that's
set in the factory's config, whatever its value."""

import ast
import asyncio
import inspect
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from claude_agent_sdk import ClaudeAgentOptions

import software_factory
from software_factory.conftest import commit_file, run_git
from software_factory.evals.case import load_case
from software_factory.evals.eval_run import EvalServices
from software_factory.evals.graders import RoleGrader
from software_factory.evals.judge import judge_grader
from software_factory.evals.skill_run import case_skill_run, run_skill_once
from software_factory.evals.test_skill_run import write_limits_case
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.loop.comment_check import check_comments
from software_factory.loop.fake_comment_check import NO_FLAG
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest
    from pydantic import JsonValue

SOURCE = Path(software_factory.__file__).parent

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
VERDICT: JsonValue = {"verdict": "pass", "reason": "The result says so."}


def config_with_limit(folder: Path, limit: int) -> Path:
    """A copy of the factory's config, in `folder`, with the message limit `limit`."""
    shipped = (SOURCE / "factory.toml").read_text(encoding="utf-8")
    text, changed = re.subn(
        r"^message_limit_bytes = .*$",
        f"message_limit_bytes = {limit}",
        shipped,
        flags=re.MULTILINE,
    )
    assert changed == 1, "factory.toml doesn't set message_limit_bytes once."
    config = folder / "factory.toml"
    config.write_text(text, encoding="utf-8")
    return config


def places_that_make_options() -> set[str]:
    """The file and line of each call in the factory's code, tests left out, that
    makes a session's options."""
    return {
        f"{path.relative_to(SOURCE)}:{node.lineno}"
        for path in SOURCE.rglob("*.py")
        if not path.name.startswith("test_")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and ast.unparse(node.func).split(".")[-1] == "ClaudeAgentOptions"
    }


@dataclass
class PlacesReached:
    """The file and line of each call in the factory's code that made a session's
    options while the test ran."""

    places: set[str] = field(default_factory=set)

    def watch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        noting = self.noting(ClaudeAgentOptions.__init__)
        monkeypatch.setattr(ClaudeAgentOptions, "__init__", noting)

    def noting[**P](self, make: Callable[P, None]) -> Callable[P, None]:
        """`make`, which also notes the place that called it."""

        def make_and_note(*args: P.args, **kwargs: P.kwargs) -> None:
            here = inspect.currentframe()
            caller = here.f_back if here is not None else None
            assert caller is not None
            path = Path(caller.f_code.co_filename)
            # A copy of the options is made in the standard library's code.
            if path.is_relative_to(SOURCE):
                self.places.add(f"{path.relative_to(SOURCE)}:{caller.f_lineno}")
            make(*args, **kwargs)

        return make_and_note


def answering(answer: JsonValue) -> FakeQuery:
    """A Claude Code whose sessions each hand back `answer`."""
    return FakeQuery([[result_message(structured_output=answer)] for _ in range(10)])


def start_role(folder: Path) -> FakeQuery:
    claude_code = answering(IMPLEMENTER_RESULT)
    runner = RoleRunner(claude_code, transcripts=folder / "run")
    user = FAKE_ROLE_USERS.implementer
    asyncio.run(runner.start(IMPLEMENTER, "Do the work.", folder, user))
    return claude_code


def start_skill_run(folder: Path) -> FakeQuery:
    claude_code = answering(None)
    services = EvalServices(
        role_query=FakeQuery([]),
        judge_query=answering(VERDICT),
        session_query=claude_code,
        transcripts=folder / "transcripts",
        role_users=FAKE_ROLE_USERS,
    )
    case = load_case(write_limits_case(folder))
    asyncio.run(run_skill_once(case_skill_run(case, 1, ablation=False), services))
    return claude_code


def start_judges() -> FakeQuery:
    claude_code = answering(VERDICT)
    grader = RoleGrader(file="01-tiles.md", statement="The result names the tiles.")
    asyncio.run(judge_grader(claude_code, grader, IMPLEMENTER_RESULT))
    return claude_code


def start_comment_check(folder: Path) -> FakeQuery:
    claude_code = answering(NO_FLAG)
    repo = folder / "repo"
    repo.mkdir()
    run_git("init", "--quiet", cwd=repo)
    base = commit_file(repo, "README", "A shop.\n")
    code = "# The checkout calls this.\ndef total(prices):\n    return sum(prices)\n"
    head = commit_file(repo, "prices.py", code)
    asyncio.run(check_comments(claude_code, repo, base, head))
    return claude_code


def limits_of_every_session(folder: Path) -> dict[str, set[int | None]]:
    """The limits the sessions of each kind got, by the kind's name."""
    sessions = {
        "role": start_role(folder),
        "skill run": start_skill_run(folder),
        "judge": start_judges(),
        "comment check": start_comment_check(folder),
    }
    return {
        kind: {options.max_buffer_size for options in claude_code.options}
        for kind, claude_code in sessions.items()
    }


def test_every_session_gets_the_message_limit_that_is_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reached = PlacesReached()
    reached.watch(monkeypatch)

    # Two limits in one process, so a limit read once, such as when a module is
    # imported, fails for the second.
    for limit in (50_000, 70_000):
        folder = tmp_path / str(limit)
        folder.mkdir()
        config = config_with_limit(folder, limit)
        monkeypatch.setattr("software_factory.config.CONFIG_FILE", config)

        limits = limits_of_every_session(folder)

        # TR-741-1.
        assert limits == {
            "role": {limit},
            "skill run": {limit},
            "judge": {limit},
            "comment check": {limit},
        }

    # TR-741-1: the sessions above come from every place that makes a session's
    # options. For a place added later, start a session from it above too.
    assert reached.places == places_that_make_options()
