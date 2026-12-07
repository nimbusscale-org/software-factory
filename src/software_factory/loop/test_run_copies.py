"""Tests of where a run keeps its copies, in the copies folder the SFE mounts, and when
it removes them."""

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

import pytest

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.github.fake_github import REPO
from software_factory.loop.admission import RunRefusedError
from software_factory.loop.conftest import (
    FACTORY_VERSION,
    RUN_FOLDER,
    STANDARDS_PLUGIN,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    push_settings,
    quality_reviewer_turn,
    start_run,
    stopped_quality_reviewer_turn,
)
from software_factory.loop.fake_comment_check import flagging_no_comment
from software_factory.loop.run import RunEndedError, Services
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.roles.fake_agent_sdk import RawMessage, RoleTurn


def copies_folder(tmp_path: Path) -> Path:
    """The run's copies folder, which the SFE mounts, so it's there before the run."""
    copies = tmp_path / "copies"
    copies.mkdir()
    return copies


def services_with_copies(
    github: FakeGitHub, roles: ScriptedQuery, remote: Path, copies: Path
) -> Services:
    return Services(
        graphql=github,
        runner=RoleRunner(roles),
        copies=copies,
        remote=lambda repo: Remote(str(remote) if repo == REPO else ""),
        factory_version=FACTORY_VERSION,
        run_folder_name=RUN_FOLDER,
        comment_check_query=flagging_no_comment,
        role_users=FAKE_ROLE_USERS,
        standards_plugin=STANDARDS_PLUGIN,
    )


@dataclass
class Folders:
    """The folder each turn a test plays ran in, in the order they ran."""

    seen: list[Path] = field(default_factory=list)

    def of(self, turn: RoleTurn) -> RoleTurn:
        def play(cwd: Path) -> list[RawMessage]:
            self.seen.append(cwd)
            return turn.play(cwd)

        return replace(turn, play=play)


def test_each_copy_is_at_a_path_that_names_its_job(
    remote: Path, tmp_path: Path
) -> None:
    copies = copies_folder(tmp_path)
    implementer, quality_reviewer, doc_reviewer, fix_validator = (
        Folders(),
        Folders(),
        Folders(),
        Folders(),
    )
    roles = ScriptedQuery(
        [
            implementer.of(implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles")),
            quality_reviewer.of(
                quality_reviewer_turn(
                    [finding("important", "The deal skips the last player.")]
                )
            ),
            doc_reviewer.of(doc_reviewer_turn()),
            implementer.of(
                implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player")
            ),
            fix_validator.of(accepting_fix_validator_turn(["R1-1"])),
        ]
    )

    start_run(services_with_copies(fake_github(), roles, remote, copies))

    assert not roles.turns
    # TD-381-2: the working copy is at working-copy/<repo's name> in the copies folder.
    working_copy = copies / "working-copy" / REPO.name
    assert implementer.seen == [working_copy, working_copy]
    # TD-381-2: a round's review copy is at round-<round number>/<role user's name>.
    assert quality_reviewer.seen == [copies / "round-1" / "quality-reviewer"]
    assert doc_reviewer.seen == [copies / "round-1" / "doc-reviewer"]
    # TD-381-2: the fix validator's validation copy is at
    # round-<round number>-fix-check-<check number>/fix-validator.
    assert fix_validator.seen == [copies / "round-1-fix-check-1" / "fix-validator"]


def test_run_that_opens_its_pr_removes_its_copies(remote: Path, tmp_path: Path) -> None:
    copies = copies_folder(tmp_path)
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services_with_copies(github, roles, remote, copies))

    assert len(github.pull_requests) == 1
    # TR-524-1.
    assert list(copies.iterdir()) == []


def test_refused_run_removes_its_copies(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    copies = copies_folder(tmp_path)
    # The run clones its working copy, and then the admission phase refuses it.
    push_settings(author, "[turn_budgets]\nimplementer = 0\n")

    with pytest.raises(RunRefusedError):
        start_run(
            services_with_copies(fake_github(), ScriptedQuery([]), remote, copies)
        )

    # TR-524-1.
    assert list(copies.iterdir()) == []


def test_run_that_ends_without_its_pr_keeps_its_working_copy(
    remote: Path, tmp_path: Path
) -> None:
    copies = copies_folder(tmp_path)
    roles = ScriptedQuery(
        [
            implementer_turn(
                {"TILES.md": "Half the tiles\n"},
                "Stop",
                stopped="`make check` printed: make: uv: No such file or directory.",
            )
        ]
    )

    with pytest.raises(RunEndedError):
        start_run(services_with_copies(fake_github(), roles, remote, copies))

    # TR-524-2.
    working_copy = copies / "working-copy" / REPO.name
    assert (working_copy / "TILES.md").read_text() == "Half the tiles\n"


def test_run_that_ends_in_a_review_keeps_the_reviewers_copy(
    remote: Path, tmp_path: Path
) -> None:
    copies = copies_folder(tmp_path)
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            stopped_quality_reviewer_turn(
                "Bash(python -c ...) was refused by the permission rules."
            ),
            doc_reviewer_turn(),
        ]
    )

    with pytest.raises(RunEndedError):
        start_run(services_with_copies(fake_github(), roles, remote, copies))

    # TR-524-2.
    assert (copies / "working-copy" / REPO.name / "TILES.md").read_text() == "Tiles\n"
    review_copy = copies / "round-1" / "quality-reviewer"
    assert (review_copy / "TILES.md").read_text() == "Tiles\n"
