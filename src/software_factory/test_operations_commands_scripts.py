"""Tests of how the operations plugin's commands copy the scripts out of the published
image, and of how a signal stops them, with stand-ins for docker and gh on the PATH."""

import asyncio
import time
from typing import TYPE_CHECKING

import pytest

from software_factory.test_operations_commands import (
    CONTAINER_COMMANDS,
    ENDS_WITHIN,
    REPO,
    Ended,
    Machine,
    end_of,
    make_machine,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return make_machine(tmp_path)


def scripts_of(version: str) -> dict[str, str]:
    """A run-sfe.sh that needs another file next to it, which `docker cp` copies after
    it."""
    return {
        "run-sfe.sh": (
            "set -euo pipefail\n"
            'here="$(cd "$(dirname "$0")" && pwd)"\n'
            'source "$here/version.sh"\n'
            'echo "$version $SFE_PULLED_IMAGE $*"\n'
            'echo "$here" >&2\n'
        ),
        "version.sh": f"version={version}\n",
    }


async def wait_for_file(path: Path) -> None:
    ends = time.monotonic() + ENDS_WITHIN
    while not await asyncio.to_thread(path.exists):
        assert time.monotonic() < ends, f"{path.name} was never made"
        await asyncio.sleep(0.05)


def test_run_sfe_runs_the_script_of_the_newest_image(machine: Machine) -> None:
    cache = machine.folder / "home" / ".cache" / "software-factory"
    for version in ("aaaaaaaaaaaa", "bbbbbbbbbbbb"):
        image = machine.publish(version, scripts_of(version))

        # The second call finds the scripts already copied.
        for _ in range(2):
            ended = machine.call("run-sfe", REPO, "5")

            assert ended.returncode == 0, ended.stderr
            # AD-689-2: the script comes from the newest image, and gets that image's
            # ID, so the SFE runs the same one.
            assert ended.stdout == f"{version} {image} {REPO} 5\n"
            # AD-689-2: the plugin holds no copy, so the script runs from the cache.
            assert str(cache) in ended.stderr


def test_the_slot_command_reserves_a_slot_from_any_folder(machine: Machine) -> None:
    machine.publish("aaaaaaaaaaaa")

    ended = machine.call("wait-and-reserve-sfe-slot", REPO, "5")

    assert ended.returncode == 0, ended.stderr
    # AD-689-2: the image's script did its work on the machine, in no container.
    data = machine.folder / "home" / ".local" / "share" / "software-factory"
    reservations = data / "runs-sfe-slot-reservations"
    assert len(list(reservations.iterdir())) == 1
    assert machine.containers() == []


def test_two_commands_at_once_each_run_whole_scripts(machine: Machine) -> None:
    image = machine.publish("aaaaaaaaaaaa", scripts_of("aaaaaaaaaaaa"))
    (machine.docker / "slow-copy").touch()

    async def run_both() -> list[Ended]:
        first = await machine.start("run-sfe", REPO, "1")
        # The second starts while the first has copied only a part of the scripts.
        await wait_for_file(machine.docker / "copy-started")
        second = await machine.start("run-sfe", REPO, "2")
        return list(await asyncio.gather(end_of(first), end_of(second)))

    ended = asyncio.run(run_both())

    # AD-689-2: each command runs the scripts the image holds, never half a copy.
    assert [end.returncode for end in ended] == [0, 0], ended
    assert [end.stdout for end in ended] == [
        f"aaaaaaaaaaaa {image} {REPO} {issue}\n" for issue in ("1", "2")
    ]


def test_a_copy_that_failed_partway_is_never_run(machine: Machine) -> None:
    image = machine.publish("aaaaaaaaaaaa", scripts_of("aaaaaaaaaaaa"))
    (machine.docker / "cp-fails").touch()

    failed = machine.call("run-sfe", REPO, "1")
    ended = machine.call("run-sfe", REPO, "2")

    # AD-689-2: the next command copies the image's scripts again.
    assert failed.returncode != 0
    assert failed.stdout == ""
    assert ended.returncode == 0, ended.stderr
    assert ended.stdout == f"aaaaaaaaaaaa {image} {REPO} 2\n"


@pytest.mark.parametrize(
    "command", ["run-sfe", "run-in-image", "check-page", *CONTAINER_COMMANDS]
)
def test_a_signal_that_stops_a_command_stops_its_container(
    machine: Machine, command: str
) -> None:
    machine.publish("aaaaaaaaaaaa")
    (machine.docker / "hang").touch()

    async def stop_it() -> None:
        process = await machine.start(command, REPO, "5")
        await wait_for_file(machine.docker / "running")
        process.terminate()
        await end_of(process)

    asyncio.run(stop_it())

    # AD-689-2: the image's code never works on after its command was stopped.
    assert (machine.docker / "stopped").exists()
