"""Tests of FACTORY_RESET_MARGIN_SECONDS, the setting for how long after the usage
limit's reset `tools/run-sfe.sh --wait-for-reset` waits."""

from typing import TYPE_CHECKING

import pytest

from software_factory import test_run_sfe_resume
from software_factory.test_run_sfe_resume import REPO, Ended, make_run, run_sfe

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe_resume.main_version

MARGIN = "FACTORY_RESET_MARGIN_SECONDS"
# The script doesn't wait for the limit when it ends this soon after the SFE.
NO_WAIT = 3.0


def ended_on_the_limit(
    tmp_path: Path, *args: str, margin: str, reset_seconds_ago: int
) -> Ended:
    """Runs the script with `margin` as the reset margin, for a run that ends on the
    5-hour limit, which reset `reset_seconds_ago` before the run ended."""
    return run_sfe(
        tmp_path,
        *args,
        USAGE_LIMIT="five_hour",
        RESETS_IN=str(-reset_seconds_ago),
        **{MARGIN: margin},
    )


@pytest.mark.parametrize("resume", [False, True])
def test_waits_until_the_reset_margin_has_passed(
    tmp_path: Path, *, resume: bool
) -> None:
    if resume:
        make_run(tmp_path)
    options = ["--wait-for-reset", *(["--resume"] if resume else [])]

    # The reset time is in whole seconds, so 5 to 6 seconds of the margin are left when
    # the SFE ends.
    ended = ended_on_the_limit(
        tmp_path, *options, REPO, "1", margin="306", reset_seconds_ago=300
    )

    assert ended.returncode == 0, ended.stderr
    assert ended.after_docker is not None
    # TR-525-1.
    assert 4.5 <= ended.after_docker < 30


def test_doesnt_wait_once_the_reset_margin_has_passed(tmp_path: Path) -> None:
    ended = ended_on_the_limit(
        tmp_path, "--wait-for-reset", REPO, "1", margin="2", reset_seconds_ago=10
    )

    assert ended.returncode == 0, ended.stderr
    assert ended.after_docker is not None
    # TR-525-1.
    assert ended.after_docker < NO_WAIT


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
