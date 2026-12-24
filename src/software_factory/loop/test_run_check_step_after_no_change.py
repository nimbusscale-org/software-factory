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
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

FLAKY_FAILURE = "A flaky test failed"


def flaky_makefile(marker: Path) -> str:
    """A Makefile whose `make check` fails the first time it runs on work that has
    TILES.md, and passes each time after. It notes the failure in `marker`, outside
    the repo, so the work stays the same. On the default branch it passes, so the run
    isn't refused."""
    return (
        "setup:\n\t@true\n\n"
        f"check:\n\t@if test -f TILES.md && ! test -f '{marker}'; then"
        f" touch '{marker}'; echo '{FLAKY_FAILURE}'; exit 1; fi\n\n"
        "test:\n\t@true\n"
    )


def test_check_step_runs_again_after_a_try_that_changes_no_file(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": flaky_makefile(tmp_path / "flaked")})
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            # The try finds the check passes, so it changes no file.
            implementer_turn({}, "The check passes, so change nothing"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-794-1: the check step's failure went back to the implementer as a try.
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert FLAKY_FAILURE in retry_prompt
    # FR-162, FR-794-1: the check step ran again on the try that changed no file, and
    # passed, so the run went on to the reviews and its PR opened, with no second try.
    assert len(github.pull_requests) == 1
    assert board_status(github) == "In review"
