"""Tests of tools/run-sfe.sh called as root, with stand-ins for docker, gh and id on the
PATH."""

from typing import TYPE_CHECKING

from software_factory import test_run_sfe
from software_factory.test_run_sfe_owner_id import call_script
from software_factory.test_run_sfe_resume import REPO, make_run, runs_folder

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe.main_version

ROOT_ID = "0"


def test_a_run_started_as_root_makes_no_run_folder(tmp_path: Path) -> None:
    ended = call_script(tmp_path, "run-sfe.sh", REPO, "1", owner_id=ROOT_ID)

    # Bug: a call as root left a run folder behind for a run that never started.
    assert ended.returncode != 0
    assert "root" in ended.stderr
    assert ended.run_args is None
    assert not runs_folder(tmp_path).exists()


def test_a_resume_as_root_leaves_the_run_as_it_was(tmp_path: Path) -> None:
    folder = make_run(tmp_path)

    ended = call_script(tmp_path, "run-sfe.sh", "--resume", REPO, "1", owner_id=ROOT_ID)

    # Bug: a resume as root recorded a resume that never ran, and removed the run's end.
    assert ended.returncode != 0
    assert "root" in ended.stderr
    assert ended.run_args is None
    assert (folder / "run-end.json").exists()
    assert not (folder / "resumes.jsonl").exists()
