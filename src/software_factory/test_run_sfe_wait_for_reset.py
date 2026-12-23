"""Tests of `tools/run-sfe.sh --wait-for-reset`, with stand-ins for docker and gh on
the PATH."""

from typing import TYPE_CHECKING

from software_factory import test_run_sfe_resume
from software_factory.test_run_sfe_resume import REPO, Ended, make_run, run_sfe

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe_resume.main_version

# The stand-in for Docker records an end on a limit that reset 200 seconds before the
# SFE ended. The reset margin then ends 5 to 6 seconds after the SFE ended, since the
# reset time is in whole seconds.
RESET_200_SECONDS_AGO = "-200"
RESET_MARGIN = "206"
# The script doesn't wait for the limit when it ends this soon after the SFE.
NO_WAIT = 3.0
# The SFE ends with this, as a run that ends without a PR does.
DOCKER_EXIT = "1"


def after_docker(ended: Ended) -> float:
    """The seconds from the SFE's end to the script's, once it's checked that the
    script took --wait-for-reset as its own option."""
    assert ended.returncode == int(DOCKER_EXIT), ended.stderr
    assert ended.docker_args is not None
    assert "--wait-for-reset" not in ended.docker_args
    assert ended.after_docker is not None
    return ended.after_docker


def test_waits_until_the_reset_margin_has_passed_since_the_5_hour_limit_reset(
    tmp_path: Path,
) -> None:
    ended = run_sfe(
        tmp_path,
        "--wait-for-reset",
        REPO,
        "1",
        USAGE_LIMIT="five_hour",
        RESETS_IN=RESET_200_SECONDS_AGO,
        FACTORY_RESET_MARGIN_SECONDS=RESET_MARGIN,
        DOCKER_EXIT=DOCKER_EXIT,
    )

    # TR-525-1: it then exits with the SFE's exit code, as it would have.
    assert 4.5 <= after_docker(ended) < 30


def test_waits_after_a_resume_that_ends_on_the_5_hour_limit(tmp_path: Path) -> None:
    make_run(tmp_path)

    ended = run_sfe(
        tmp_path,
        "--wait-for-reset",
        "--resume",
        REPO,
        "1",
        USAGE_LIMIT="five_hour",
        RESETS_IN=RESET_200_SECONDS_AGO,
        FACTORY_RESET_MARGIN_SECONDS=RESET_MARGIN,
        DOCKER_EXIT=DOCKER_EXIT,
    )

    # TR-525-1.
    assert 4.5 <= after_docker(ended) < 30


def test_doesnt_wait_for_another_limit(tmp_path: Path) -> None:
    ended = run_sfe(
        tmp_path,
        "--wait-for-reset",
        REPO,
        "1",
        USAGE_LIMIT="seven_day",
        RESETS_IN=RESET_200_SECONDS_AGO,
        FACTORY_RESET_MARGIN_SECONDS=RESET_MARGIN,
        DOCKER_EXIT=DOCKER_EXIT,
    )

    # TR-525-1: it waits only for the 5-hour limit.
    assert after_docker(ended) < NO_WAIT


def test_doesnt_wait_once_the_reset_margin_has_passed(tmp_path: Path) -> None:
    ended = run_sfe(
        tmp_path,
        "--wait-for-reset",
        REPO,
        "1",
        USAGE_LIMIT="five_hour",
        RESETS_IN=RESET_200_SECONDS_AGO,
        FACTORY_RESET_MARGIN_SECONDS="150",
        DOCKER_EXIT=DOCKER_EXIT,
    )

    # TR-525-1: it waits until the reset margin has passed, and no longer.
    assert after_docker(ended) < NO_WAIT
