"""Tests of what `tools/run-sfe.sh --resume` records in a run's folders, with stand-ins
for docker and gh on the PATH."""

import json
import re
import time
from typing import TYPE_CHECKING

from software_factory import test_run_sfe_resume
from software_factory.test_run_sfe_resume import (
    COPIES_MOUNT,
    ENDED_WITHOUT_PR,
    REPO,
    RUN_BRANCH,
    Run,
    make_run,
    run_sfe,
    volume,
)

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe_resume.main_version


def resumes(folder: Path) -> list[dict[str, object]]:
    lines = (folder / "resumes.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


def test_records_when_it_resumed_and_the_end_the_run_had(tmp_path: Path) -> None:
    folder = make_run(tmp_path)
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    ended = run_sfe(tmp_path, "--resume", REPO, "1")

    assert ended.returncode == 0, ended.stderr
    finished = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    [resume] = resumes(folder)
    # FR-381-10.
    resumed_at = resume["resumed_at"]
    assert isinstance(resumed_at, str)
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", resumed_at)
    assert started <= resumed_at <= finished
    # TR-525-2: the end moves into the record of the resume, so the resumed run has no
    # recorded end while it goes.
    assert resume["previous_end"] == ENDED_WITHOUT_PR
    assert (tmp_path / "records" / "run-end-at-start").read_text().strip() == "no"
    assert not (folder / "run-end.json").exists()


def test_records_no_end_for_a_run_whose_machine_stopped(tmp_path: Path) -> None:
    folder = make_run(tmp_path, Run(run_end=None))

    ended = run_sfe(tmp_path, "--resume", REPO, "1")

    assert ended.returncode == 0, ended.stderr
    # FR-381-10: a run whose machine stopped had no end, so its resume records none.
    [resume] = resumes(folder)
    assert resume["previous_end"] is None


def test_a_second_resume_records_the_end_of_the_first(tmp_path: Path) -> None:
    folder = make_run(tmp_path)
    first = run_sfe(
        tmp_path, "--resume", REPO, "1", USAGE_LIMIT="five_hour", RESETS_IN="3600"
    )
    assert first.returncode == 0, first.stderr
    first_resume_end = json.loads((folder / "run-end.json").read_text())

    second = run_sfe(tmp_path, "--resume", REPO, "1")

    assert second.returncode == 0, second.stderr
    # FR-381-10, TR-525-2: each resume adds its own line, with the end just before it.
    assert [resume["previous_end"] for resume in resumes(folder)] == [
        ENDED_WITHOUT_PR,
        first_resume_end,
    ]
    assert not (folder / "run-end.json").exists()


def test_makes_the_copies_folder_again_for_a_run_that_has_none(tmp_path: Path) -> None:
    refused = {**ENDED_WITHOUT_PR, "outcome": "refused", "reason": "No such issue."}
    folder = make_run(
        tmp_path,
        Run(
            jobs=[{"line": "run_branch", "run_branch": RUN_BRANCH}],
            run_end=refused,
            copies=None,
        ),
    )

    ended = run_sfe(tmp_path, "--resume", REPO, "1")

    assert ended.returncode == 0, ended.stderr
    assert ended.docker_args is not None
    # TD-381-1, TR-521-1: the copies folder the SFE gets is in a holder only the owner
    # can open, with the modes a new run's has.
    copies = volume(ended.docker_args, COPIES_MOUNT)
    assert copies == folder.parent / f"{folder.name}-copies" / "copies"
    modes = (tmp_path / "records" / "copies-modes").read_text().split()
    assert modes == ["711", "700"]
    # TR-522-1: the resumed run left its copies folder empty, so its holder is gone.
    assert not copies.parent.exists()
