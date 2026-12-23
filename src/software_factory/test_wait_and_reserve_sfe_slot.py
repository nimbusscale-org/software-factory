"""Tests of tools/wait-and-reserve-sfe-slot.sh, with a stand-in for docker on the
PATH."""

import asyncio
import os
import shutil
import signal
import time
from dataclasses import dataclass
from pathlib import Path

from software_factory.git.command import REPO_ENV_VARS

SCRIPT = Path(__file__).parents[2] / "tools" / "wait-and-reserve-sfe-slot.sh"
REPO = "example-org/example-repo"
# The script counts as soon as it starts, so with a free slot it ends well within this.
ENDS_WITHIN = 20.0
# It counts again only a minute later, so with no free slot it's still waiting then.
STILL_WAITING_AFTER = 4.0
MINUTE = 60

# Each call's arguments go on a line of the file DOCKER_CALLS names. `docker ps` that
# filters on the label software-factory.run-folder prints SFES_RUNNING container IDs,
# after PS_DELAY seconds, so two scripts that count at once overlap.
FAKE_DOCKER = """#!/usr/bin/env bash
echo "$*" >> "$DOCKER_CALLS"
if [[ "$1" == ps && "$*" == *label=software-factory.run-folder* ]]; then
  sleep "${PS_DELAY:-0}"
  for ((i = 0; i < ${SFES_RUNNING:-0}; i++)); do printf 'c0ffee%06d\\n' "$i"; done
fi
"""


@dataclass
class Slots:
    """The machine a test runs the script on."""

    environment: dict[str, str]
    reservations: Path
    docker_calls: Path


def make_slots(tmp_path: Path, sfes_running: int, **settings: str) -> Slots:
    """Puts the stand-in for docker on the PATH, with `sfes_running` SFEs running, and
    an env file that sets no runs folder, so the default one is used."""
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir(exist_ok=True)
    (bin_folder / "docker").write_text(FAKE_DOCKER)
    (bin_folder / "docker").chmod(0o755)
    env_file = tmp_path / ".env"
    env_file.write_text("FACTORY_CLAUDE_CODE_OAUTH_TOKEN=token\n")
    data = tmp_path / "data"
    docker_calls = tmp_path / "docker-calls"
    environment = {
        **{
            name: value
            for name, value in os.environ.items()
            if name not in REPO_ENV_VARS
            and name not in {"FACTORY_SFES_AT_ONCE", "FACTORY_SLOT_HOLD_MINUTES"}
        },
        "PATH": f"{bin_folder}:{os.environ['PATH']}",
        "FACTORY_ENV_FILE": str(env_file),
        "XDG_DATA_HOME": str(data),
        "DOCKER_CALLS": str(docker_calls),
        "SFES_RUNNING": str(sfes_running),
        **settings,
    }
    reservations = data / "software-factory" / "runs-sfe-slot-reservations"
    return Slots(environment, reservations, docker_calls)


def reservation_files(slots: Slots) -> list[Path]:
    if not slots.reservations.exists():
        return []
    return sorted(slots.reservations.iterdir())


async def start(slots: Slots, *args: str) -> asyncio.subprocess.Process:
    bash = shutil.which("bash")
    assert bash is not None
    return await asyncio.create_subprocess_exec(
        bash,
        str(SCRIPT),
        *args,
        env=slots.environment,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True,
    )


def stop(process: asyncio.subprocess.Process) -> None:
    """Stops the script and the commands it started, such as a sleep."""
    if process.returncode is None:
        os.killpg(process.pid, signal.SIGKILL)


async def ended_codes(
    slots: Slots, calls: list[list[str]], seconds: float
) -> list[int | None]:
    """Starts a call of the script for each list of arguments at once, and hands back
    each one's exit code once `seconds` have passed, or None for one still running."""
    processes = [await start(slots, *args) for args in calls]
    try:
        await asyncio.wait(
            [asyncio.ensure_future(process.wait()) for process in processes],
            timeout=seconds,
        )
        return [process.returncode for process in processes]
    finally:
        for process in processes:
            stop(process)
        await asyncio.gather(*(process.wait() for process in processes))


def run_to_end(slots: Slots, *args: str) -> int | None:
    [code] = asyncio.run(ended_codes(slots, [list(args)], ENDS_WITHIN))
    return code


def still_waits(slots: Slots, *args: str) -> bool:
    [code] = asyncio.run(ended_codes(slots, [list(args)], STILL_WAITING_AFTER))
    return code is None


def test_reserves_a_slot_at_once_while_fewer_than_4_sfes_run(tmp_path: Path) -> None:
    slots = make_slots(tmp_path, sfes_running=3)

    code = run_to_end(slots, REPO, "1")

    # FR-630-1, FR-630-2: with no limit set, it's 4.
    assert code == 0
    assert len(reservation_files(slots)) == 1


def test_waits_while_4_sfes_run(tmp_path: Path) -> None:
    slots = make_slots(tmp_path, sfes_running=4)

    # FR-630-1, FR-630-2.
    assert still_waits(slots, REPO, "1")
    assert reservation_files(slots) == []


def test_waits_at_the_limit_the_machine_sets(tmp_path: Path) -> None:
    slots = make_slots(tmp_path, sfes_running=2, FACTORY_SFES_AT_ONCE="2")

    # FR-630-1.
    assert still_waits(slots, REPO, "1")
    assert reservation_files(slots) == []


def test_reserves_under_a_limit_above_4(tmp_path: Path) -> None:
    slots = make_slots(tmp_path, sfes_running=5, FACTORY_SFES_AT_ONCE="6")

    code = run_to_end(slots, REPO, "1")

    # FR-630-1.
    assert code == 0
    assert len(reservation_files(slots)) == 1


def test_counts_the_slots_given_to_run_supervisors(tmp_path: Path) -> None:
    slots = make_slots(tmp_path, sfes_running=2)
    for issue in ("2", "3"):
        assert run_to_end(slots, REPO, issue) == 0

    # FR-630-2: 2 SFEs and 2 run supervisors given a slot fill the 4 slots.
    assert still_waits(slots, REPO, "1")
    assert len(reservation_files(slots)) == 2


def test_counts_a_slot_given_within_the_slot_hold_time(tmp_path: Path) -> None:
    slots = make_slots(tmp_path, sfes_running=1, FACTORY_SLOT_HOLD_MINUTES="40")
    for issue in ("2", "3", "4"):
        assert run_to_end(slots, REPO, issue) == 0
    given_at = time.time() - 39 * MINUTE
    for path in reservation_files(slots):
        os.utime(path, (given_at, given_at))

    # FR-630-2, TR-630-3: a run supervisor given a slot within the slot hold time
    # may not have started its SFE yet.
    assert still_waits(slots, REPO, "1")
    assert len(reservation_files(slots)) == 3


def test_ignores_and_deletes_a_slot_older_than_the_slot_hold_time(
    tmp_path: Path,
) -> None:
    slots = make_slots(tmp_path, sfes_running=1, FACTORY_SLOT_HOLD_MINUTES="40")
    for issue in ("2", "3", "4"):
        assert run_to_end(slots, REPO, issue) == 0
    given_at = time.time() - 41 * MINUTE
    for path in reservation_files(slots):
        os.utime(path, (given_at, given_at))

    code = run_to_end(slots, REPO, "1")

    # TR-630-3: a slot older than the slot hold time isn't counted, so only the one
    # given now is left.
    assert code == 0
    [path] = reservation_files(slots)
    assert path.stat().st_mtime > given_at + 40 * MINUTE


def test_release_frees_only_the_issues_slot(tmp_path: Path) -> None:
    slots = make_slots(tmp_path, sfes_running=0)
    for repo, issue in ((REPO, "1"), (REPO, "2"), ("example-org/other-repo", "1")):
        assert run_to_end(slots, repo, issue) == 0

    code = run_to_end(slots, "--release", REPO, "1")

    # FR-630-2: the run supervisor's slot is freed once it's done.
    assert code == 0
    assert len(reservation_files(slots)) == 2
    assert run_to_end(slots, "--release", REPO, "2") == 0
    assert run_to_end(slots, "--release", "example-org/other-repo", "1") == 0
    assert reservation_files(slots) == []


def test_release_of_an_issue_with_no_slot_succeeds(tmp_path: Path) -> None:
    slots = make_slots(tmp_path, sfes_running=0)

    code = run_to_end(slots, "--release", REPO, "1")

    # FR-630-2: the run's SFE frees the slot once it starts, so the release after the
    # run supervisor's summary often finds none.
    assert code == 0
    assert reservation_files(slots) == []


def test_stops_no_sfe_while_more_run_than_the_limit(tmp_path: Path) -> None:
    slots = make_slots(tmp_path, sfes_running=6)

    # FR-630-3: it only waits.
    assert still_waits(slots, REPO, "1")
    calls = slots.docker_calls.read_text().splitlines()
    assert calls
    assert all(call.split()[0] == "ps" for call in calls)


def test_two_scripts_are_never_both_given_the_last_slot(tmp_path: Path) -> None:
    slots = make_slots(tmp_path, sfes_running=3, PS_DELAY="0.5")
    calls = [[REPO, str(issue)] for issue in range(1, 5)]

    codes = asyncio.run(ended_codes(slots, calls, STILL_WAITING_AFTER + 2))

    # TR-630-2: of 4 scripts that count at once, one is given the last slot, and the
    # others wait.
    assert sorted(codes, key=lambda code: code is None) == [0, None, None, None]
    assert len(reservation_files(slots)) == 1
