"""Tests of the protected files a project sets: the reason the implementer's result
gives for each one the run's work changes, and their list in the run's PR."""

from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    board_status,
    doc_reviewer_turn,
    fake_github,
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
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

SETTINGS_FILE = "software-factory.toml"
SETTINGS = '[protected_files]\npaths = ["ruff.toml", "lint/"]\n'
# A project with a protected file, a protected folder, and files that aren't protected.
PROJECT = {
    SETTINGS_FILE: SETTINGS,
    "ruff.toml": "line-length = 88\n",
    "lint/rules.toml": "select = []\n",
    "linter/rules.toml": "select = []\n",
    "docs/ruff.toml": "line-length = 88\n",
}
RUFF_REASON = "The tiles module needs longer lines for its tables."
RULES_REASON = "The issue asks for the tile rules to be linted."
PR_HEADING = "## Changes to protected files"


def gives_reasons(turn: RoleTurn, reasons: Mapping[str, str]) -> RoleTurn:
    """The implementer's turn, with a reason for each protected file in `reasons` in
    its result."""

    def play(cwd: Path) -> list[RawMessage]:
        messages = turn.play(cwd)
        for message in messages:
            result = message.get("structured_output")
            if isinstance(result, dict):
                listed: list[JsonValue] = [
                    {"file": file, "reason": reason} for file, reason in reasons.items()
                ]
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


def reviews_after(*implementer_turns: RoleTurn) -> ScriptedQuery:
    """The implementer's turns, then a round whose reviews find nothing."""
    return ScriptedQuery(
        [
            *implementer_turns,
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            decision_reviewer_turn(),
        ]
    )


def test_protected_file_changed_with_no_reason_goes_back_to_the_implementer(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    roles = reviews_after(
        gives_reasons(
            implementer_turn(
                {"TILES.md": "Tiles\n", "ruff.toml": "line-length = 120\n"},
                "Add the tiles",
            ),
            {},
        ),
        gives_reasons(
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal the tiles"),
            {"ruff.toml": RUFF_REASON},
        ),
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-647-1, FR-647-2, FR-794-1: the check step failed on the protected file the
    # result gave no reason for, and the retry's message named it.
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert "ruff.toml" in retry_prompt
    # FR-647-2: the retry gave a reason, so it passed the check step, and the PR
    # opened.
    [opened] = github.pull_requests
    assert board_status(github) == "In review"
    # FR-647-3: the PR lists the protected file with the implementer's reason, under a
    # heading of its own.
    assert PR_HEADING in opened.body
    listed = opened.body.split(PR_HEADING, 1)[1]
    assert "ruff.toml" in listed
    assert RUFF_REASON in listed


def test_file_in_a_protected_folder_is_protected(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    roles = reviews_after(
        gives_reasons(
            implementer_turn(
                {"TILES.md": "Tiles\n", "lint/rules.toml": 'select = ["E"]\n'},
                "Add the tiles",
            ),
            {},
        ),
        gives_reasons(
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal the tiles"),
            {"lint/rules.toml": RULES_REASON},
        ),
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # TD-647-1: an entry that ends in `/` protects each file in its folder.
    # FR-647-2, FR-794-1.
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert "lint/rules.toml" in retry_prompt
    # FR-647-3.
    [opened] = github.pull_requests
    listed = opened.body.split(PR_HEADING, 1)[1]
    assert "lint/rules.toml" in listed
    assert RULES_REASON in listed


def test_reason_is_needed_for_a_protected_file_an_earlier_result_changed(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    roles = reviews_after(
        gives_reasons(
            implementer_turn(
                {"TILES.md": "Tiles\n", "ruff.toml": "line-length = 120\n"},
                "Add the tiles",
            ),
            {},
        ),
        # The first retry doesn't touch the protected file, and gives no reason.
        gives_reasons(
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal the tiles"),
            {},
        ),
        gives_reasons(
            implementer_turn({"RULES.md": "Rules\n"}, "Add the rules"),
            {"ruff.toml": RUFF_REASON},
        ),
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-647-2: the work changes the file against the commit the run started from, so
    # a result after the one that changed it still needs a reason for it.
    [_, first_retry, second_retry] = roles.prompts_of(IMPLEMENTER.name)
    assert "ruff.toml" in first_retry
    assert "ruff.toml" in second_retry
    # FR-647-2.
    assert len(github.pull_requests) == 1


def test_work_cant_drop_a_file_from_the_protected_files(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    roles = reviews_after(
        gives_reasons(
            implementer_turn(
                {
                    "TILES.md": "Tiles\n",
                    "ruff.toml": "line-length = 120\n",
                    SETTINGS_FILE: '[protected_files]\npaths = ["lint/"]\n',
                },
                "Add the tiles",
            ),
            {},
        ),
        gives_reasons(
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal the tiles"),
            {"ruff.toml": RUFF_REASON},
        ),
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-99, FR-647-2: the protected files are the ones the commit the work started
    # from sets, so the file the work drops from the list still needs a reason.
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert "ruff.toml" in retry_prompt


def test_files_the_project_doesnt_list_need_no_reason(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    roles = reviews_after(
        gives_reasons(
            implementer_turn(
                {
                    "TILES.md": "Tiles\n",
                    "linter/rules.toml": 'select = ["E"]\n',
                    "docs/ruff.toml": "line-length = 120\n",
                    SETTINGS_FILE: SETTINGS + "\n[check_docs]\nignore = []\n",
                },
                "Add the tiles",
            ),
            {},
        )
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-647-1, TD-647-1: only the files the project lists are protected. An entry
    # is a path from the repo's root, `lint/` doesn't cover `linter/`, and the
    # settings file isn't protected unless the project lists it.
    assert len(roles.prompts_of(IMPLEMENTER.name)) == 1
    assert len(github.pull_requests) == 1
    assert board_status(github) == "In review"
