from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    board_status,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.decision_reviewer import DECISION_REVIEWER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

REASON = "The tiles module needs longer lines for its tables."


def with_reason(turn: RoleTurn) -> RoleTurn:
    """The implementer's turn, with a reason for `ruff.toml` in its result."""

    def play(cwd: Path) -> list[RawMessage]:
        messages = turn.play(cwd)
        for message in messages:
            result = message.get("structured_output")
            if isinstance(result, dict):
                listed: list[JsonValue] = [{"file": "ruff.toml", "reason": REASON}]
                result["protected_files"] = listed
        return messages

    return replace(turn, play=play)


def decision_reviewer_turn() -> RoleTurn:
    """A decision reviewer that finds nothing, for a run that has it review the
    protected files the work changes."""

    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each change.",
            "findings": [],
            "dropped": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(DECISION_REVIEWER, turn)


PROJECT = {
    "software-factory.toml": '[protected_files]\npaths = ["ruff.toml"]\n',
    "ruff.toml": "line-length = 88\n",
}


def test_retry_that_only_gives_the_reason_passes_the_check_step(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    roles = ScriptedQuery(
        [
            implementer_turn(
                {"TILES.md": "Tiles\n", "ruff.toml": "line-length = 120\n"},
                "Add the tiles",
            ),
            # The retry changes no file, and gives the reason.
            with_reason(implementer_turn({}, "Give the reason")),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            decision_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # Bug: a retry that only added a protected file's reason to its result, and
    # changed no file, still failed the check step, and the run ended.
    [opened] = github.pull_requests
    assert board_status(github) == "In review"
    assert REASON in opened.body


def test_answer_that_changes_no_file_still_needs_the_reason(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    roles = ScriptedQuery(
        [
            with_reason(
                implementer_turn(
                    {"TILES.md": "Tiles\n", "ruff.toml": "line-length = 120\n"},
                    "Add the tiles",
                )
            ),
            quality_reviewer_turn([finding("important", "The tiles aren't dealt.")]),
            doc_reviewer_turn(),
            # The answer declines the finding, changes no file, and drops the reason.
            implementer_turn({}, "Decline", declined=[("R1-1", "They are.")]),
            with_reason(implementer_turn({}, "Give the reason again")),
            accepting_fix_validator_turn(["R1-1"]),
            decision_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-162, FR-647-2: the answer that changed no file still went through the
    # check, and the retry named the file.
    retry = roles.prompts_of(IMPLEMENTER.name)[2]
    assert "ruff.toml" in retry
    # FR-647-3.
    [opened] = github.pull_requests
    assert REASON in opened.body
