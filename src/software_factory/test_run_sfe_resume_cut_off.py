"""Tests of `tools/run-sfe.sh --resume` on run folders whose files a stop cut off, with
stand-ins for docker and gh on the PATH."""

import json
from typing import TYPE_CHECKING

from software_factory import test_run_sfe_resume
from software_factory.test_run_sfe_resume import REPO, Run, make_run, run_sfe

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe_resume.main_version


def test_resumes_past_files_a_stop_cut_off(tmp_path: Path) -> None:
    folder = make_run(tmp_path)
    (folder / "run-end.json").write_text('{"outcome": "ended_with')
    other = make_run(
        tmp_path,
        Run(name="20261205T100000Z-example-org-example-repo-3", arguments=(REPO, "3")),
    )
    (other / "run.json").write_text('{"started')

    ended = run_sfe(tmp_path, "--resume", REPO, "1")

    # Bug: a run.json or run-end.json cut off by a stop made --resume end with a
    # Python traceback, even when the cut-off file was another issue's.
    assert ended.returncode == 0, ended.stderr
    [line] = (folder / "resumes.jsonl").read_text().splitlines()
    assert json.loads(line)["previous_end"] is None
    assert not (folder / "run-end.json").exists()
