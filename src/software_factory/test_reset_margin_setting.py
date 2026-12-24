"""Tests of FACTORY_RESET_MARGIN_SECONDS, the setting for how long after the usage
limit's reset `tools/run-sfe.sh --wait-for-reset` waits."""

from typing import TYPE_CHECKING

import pytest

from software_factory import test_run_sfe_resume
from software_factory.test_run_sfe_resume import REPO, make_run, run_sfe

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe_resume.main_version

MARGIN = "FACTORY_RESET_MARGIN_SECONDS"


@pytest.mark.parametrize("margin", ["0", "-5", "1.5", "soon"])
def test_refuses_a_wrong_reset_margin_before_it_starts_an_sfe(
    tmp_path: Path, margin: str
) -> None:
    refused = run_sfe(tmp_path, "--wait-for-reset", REPO, "1", **{MARGIN: margin})

    # TR-743-1.
    assert refused.returncode != 0
    assert MARGIN in refused.stderr
    assert refused.docker_args is None


def test_refuses_a_wrong_reset_margin_only_when_it_waits_for_the_reset(
    tmp_path: Path,
) -> None:
    make_run(tmp_path)
    resume = ("--resume", REPO, "1")

    refused = run_sfe(tmp_path, "--wait-for-reset", *resume, **{MARGIN: "0"})
    started = run_sfe(tmp_path, *resume, **{MARGIN: "0"})

    # TR-743-1.
    assert refused.returncode != 0
    assert MARGIN in refused.stderr
    assert refused.docker_args is None
    # TR-743-1: without --wait-for-reset, the script isn't about to use the margin.
    assert started.returncode == 0, started.stderr
    assert started.docker_args is not None
