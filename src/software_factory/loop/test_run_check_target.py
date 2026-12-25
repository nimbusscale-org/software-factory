"""Tests of the project's `check` target in the admission phase, which looks for the
target and doesn't run it."""

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.loop.admission import RunRefusedError
from software_factory.loop.conftest import (
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.roles.fake_agent_sdk import RawMessage, RoleTurn


def noted(turn: RoleTurn, name: str, events: Path) -> RoleTurn:
    """`turn`, which adds `name` to the `events` file when it starts."""

    def play(cwd: Path) -> list[RawMessage]:
        with events.open("a") as file:
            file.write(f"{name}\n")
        return turn.play(cwd)

    return replace(turn, play=play)


@pytest.mark.parametrize(
    "files",
    [
        {"Makefile": "setup:\n\t@true\n\ntest:\n\t@true\n"},
        # A folder named for the target, with no rule for it, which make counts as
        # an up-to-date target.
        {
            "Makefile": "setup:\n\t@true\n\ntest: check\n\t@true\n",
            "check/tiles.txt": "Tiles\n",
        },
    ],
)
def test_project_with_no_check_target_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path, files: dict[str, str]
) -> None:
    push_files(author, files)
    roles = ScriptedQuery([])

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    # FR-801-1.
    assert "has no `check` target" in str(refused.value)


def test_make_check_first_runs_in_the_check_step(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    events = tmp_path / "events"
    makefile = (
        f"setup:\n\t@true\n\ncheck:\n\t@echo 'make check' >> '{events}'\n\n"
        "test:\n\t@true\n"
    )
    push_files(author, {"Makefile": makefile})
    implementer = implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles")
    roles = ScriptedQuery(
        [
            noted(implementer, "implementer", events),
            noted(quality_reviewer_turn([]), "quality reviewer", events),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    # Bug: each run ran all of `make check` before its work started, so a run was
    # refused when the checks went past their time limit on a busy server.
    # FR-162: the check step runs the project checks before the round's reviews.
    assert events.read_text().splitlines()[:3] == [
        "implementer",
        "make check",
        "quality reviewer",
    ]


def test_check_target_that_setup_adds_is_found_and_not_run(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    # The checks fail until the implementer adds the tiles.
    checks = "check:\\n\\t@test -f TILES.md\\n"
    makefile = (
        f"-include generated.mk\n\nsetup:\n\t@printf '{checks}' > generated.mk\n\n"
        "test:\n\t@true\n"
    )
    push_files(author, {"Makefile": makefile, ".gitignore": "generated.mk\n"})
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-801-1: the target is looked for after the project setup, which can add it,
    # and its recipe isn't run.
    assert "CreatePullRequest" in github.operations
