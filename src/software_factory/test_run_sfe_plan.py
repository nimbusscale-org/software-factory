"""Tests of tools/run-sfe.sh --plan, with the stand-ins for docker and gh that the tests
of run-sfe.sh use."""

import json
import re
import stat
from typing import TYPE_CHECKING

from software_factory import test_run_sfe
from software_factory.test_run_sfe import run_folder, run_sfe

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo that run_sfe runs in.
main_version = test_run_sfe.main_version


def test_plan_runs_the_plan_command_with_a_run_folder(tmp_path: Path) -> None:
    docker_args = run_sfe(tmp_path, "", "--plan", "example-org/example-repo", "5")

    folder = run_folder(tmp_path / "data" / "software-factory" / "runs")
    # FR-406-1: the SFE runs the plan command on the repo and the PR.
    entrypoint = docker_args.index("--entrypoint")
    assert docker_args[entrypoint + 1] == "/opt/sfe/venv/bin/plan"
    assert docker_args[-2:] == ["example-org/example-repo", "5"]
    # FR-406-26, FR-39.
    assert re.fullmatch(r"\d{8}T\d{6}Z-plan-example-org-example-repo-5", folder.name)
    assert f"{folder}:/home/sfe/run" in docker_args
    # FR-406-26, FR-91.
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    # FR-406-26, FR-44.
    run = json.loads((folder / "run.json").read_text())
    assert run["entrypoint"] == "/opt/sfe/venv/bin/plan"
    assert run["arguments"] == ["example-org/example-repo", "5"]
