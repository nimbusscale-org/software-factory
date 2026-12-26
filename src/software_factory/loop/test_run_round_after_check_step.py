"""Tests that a run's round starts as soon as the implementer's work passes the check
step, by the jobs its progress comment lists."""

from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    doc_reviewer_turn,
    finding,
    implementer_turn,
    push_files,
    quality_reviewer_turn,
)
from software_factory.loop.test_run_progress_comment import (
    job_lines,
    progress_github,
    progress_services,
    run_to_its_end,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.fix_validator import FIX_VALIDATOR

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

# `make check` fails while BROKEN.md is there.
MAKEFILE = (
    "setup:\n\t@true\n\n"
    "check:\n\t@if test -f BROKEN.md; then echo 'BROKEN.md is there'; exit 1; fi\n\n"
    "test:\n\t@true\n"
)
TILES = "def deal(players):\n    # The board draws them first.\n    return players\n"
REVIEWERS = ["Doc reviewer", "Quality reviewer"]


def job_names(comment: str) -> list[str]:
    return [line.removeprefix("- **").split(":** ")[0] for line in job_lines(comment)]


def rejecting_fix_validator_turn(finding_id: str) -> RoleTurn:
    verdict: JsonValue = {
        "finding_id": finding_id,
        "accepted": False,
        "reason": "It's still wrong.",
    }
    result: JsonValue = {
        "status": "done",
        "reason": "Checked the answer.",
        "verdicts": [verdict],
    }
    return RoleTurn(FIX_VALIDATOR, lambda _: [result_message(structured_output=result)])


def test_round_starts_when_the_implementers_result_passes_the_check_step(
    remote: Path, tmp_path: Path
) -> None:
    github = progress_github()
    roles = ScriptedQuery(
        [
            implementer_turn({"tiles.py": TILES}, "Deal the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    run_to_its_end(progress_services(github, roles, remote, tmp_path))

    assert not roles.turns
    names = job_names(github.progress())
    # FR-811-1: no job comes between the check step that passes and the round.
    assert names[:3] == [
        "Admission phase",
        "Implementer, the issue's work",
        "Check step",
    ]
    # Sorted, since either reviewer can be the first to start.
    assert sorted(names[3:]) == REVIEWERS
    assert len(github.pull_requests) == 1


def test_round_starts_when_a_try_passes_the_check_step(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": MAKEFILE})
    github = progress_github()
    roles = ScriptedQuery(
        [
            implementer_turn({"tiles.py": TILES, "BROKEN.md": "x\n"}, "Deal the tiles"),
            implementer_turn({"BROKEN.md": None}, "Remove the broken file"),
            quality_reviewer_turn([finding("important", "No tiles.")]),
            doc_reviewer_turn(),
            implementer_turn({"RULES.md": "Rules\n"}, "Fix it"),
            rejecting_fix_validator_turn("R1-1"),
            implementer_turn({"RULES.md": "More rules\n"}, "Fix it again"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )

    run_to_its_end(progress_services(github, roles, remote, tmp_path))

    assert not roles.turns
    names = job_names(github.progress())
    # FR-811-1: no job comes between the try that passes the check step and the round.
    # FR-745-2, FR-745-9: the comment lists each job that started, in order, and names
    # each of the implementer's jobs by what it answers.
    assert names[:5] == [
        "Admission phase",
        "Implementer, the issue's work",
        "Check step",
        "Implementer, a failed check step",
        "Check step",
    ]
    assert sorted(names[5:7]) == REVIEWERS
    assert names[7:] == [
        "Implementer, the round's findings",
        "Check step",
        "Fix validator",
        "Implementer, the fix validator's and decision reviewer's findings",
        "Check step",
        "Fix validator",
    ]
    assert len(github.pull_requests) == 1
