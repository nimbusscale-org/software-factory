from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    RUN_BRANCH,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

# `make check` leaves report.json once the work has TILES.md, until it has DONE.md too.
# On the default branch it leaves nothing, so the run isn't refused.
MAKEFILE = (
    "setup:\n\t@true\n\n"
    "check:\n\t@if test -f TILES.md && ! test -f DONE.md; then"
    " echo done > report.json; fi\n\n"
    "test:\n\t@true\n"
)


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE})
    return author


def test_make_check_that_leaves_a_file_fails_the_check_step(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            implementer_turn({"DONE.md": "Done\n"}, "Stop writing the report"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-162: a `make check` that leaves a file the repo doesn't ignore fails the
    # check step, the same way FR-108 has an acceptance test file's run fail.
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert "### `make check`" in retry_prompt
    assert "`report.json`" in retry_prompt
    # FR-162: the run puts the file back, the same way FR-109 has it do after an
    # acceptance test file's run, so the file isn't committed.
    branch_files = run_git("ls-tree", "-r", "--name-only", RUN_BRANCH, cwd=remote)
    assert "report.json" not in branch_files.split()
    assert len(github.pull_requests) == 1
