"""Tests of FACTORY_SLOT_HOLD_MINUTES, the setting for how long
tools/wait-and-reserve-sfe-slot.sh counts a slot given to a run supervisor."""

import asyncio
import os
import shutil
import time
from typing import TYPE_CHECKING

import pytest

from software_factory.test_run_sfe_resume import run_script
from software_factory.test_wait_and_reserve_sfe_slot import (
    MINUTE,
    REPO,
    SCRIPT,
    Slots,
    make_slots,
    reservation_files,
    run_to_end,
    still_waits,
)

if TYPE_CHECKING:
    from pathlib import Path

HOLD_TIME = "FACTORY_SLOT_HOLD_MINUTES"


def one_slot(tmp_path: Path, hold_minutes: str) -> Slots:
    """A machine with one SFE slot, no SFE running, and `hold_minutes` as the slot hold
    time."""
    return make_slots(
        tmp_path,
        sfes_running=0,
        FACTORY_SFES_AT_ONCE="1",
        **{HOLD_TIME: hold_minutes},
    )


def make_slot_older(slots: Slots, minutes: int) -> float:
    """Makes the one reservation as old as one given `minutes` ago, and hands back when
    that was."""
    [path] = reservation_files(slots)
    given_at = time.time() - minutes * MINUTE
    os.utime(path, (given_at, given_at))
    return given_at


# One hold time is far shorter than the other, so no one fixed time passes both.
@pytest.mark.parametrize(
    ("hold_minutes", "held_after", "free_after"), [("5", 3, 7), ("300", 290, 310)]
)
def test_counts_a_slot_only_until_the_slot_hold_time_has_passed(
    tmp_path: Path, hold_minutes: str, held_after: int, free_after: int
) -> None:
    slots = one_slot(tmp_path, hold_minutes)
    assert run_to_end(slots, REPO, "2") == 0

    make_slot_older(slots, held_after)
    # TR-630-3: the slot still counts.
    assert still_waits(slots, REPO, "1")

    given_at = make_slot_older(slots, free_after)
    # TR-630-3: the slot no longer counts, so only the one given now is left.
    assert run_to_end(slots, REPO, "1") == 0
    [path] = reservation_files(slots)
    assert path.stat().st_mtime > given_at + MINUTE


@pytest.mark.parametrize("hold_minutes", ["0", "-5", "1.5", "soon"])
def test_refuses_a_wrong_slot_hold_time_before_it_reserves_a_slot(
    tmp_path: Path, hold_minutes: str
) -> None:
    slots = one_slot(tmp_path, hold_minutes)
    bash = shutil.which("bash")
    assert bash is not None

    returncode, stderr = asyncio.run(
        run_script(bash, [str(SCRIPT), REPO, "1"], slots.environment, tmp_path)
    )

    # TR-743-1.
    assert returncode != 0
    assert HOLD_TIME in stderr
    assert reservation_files(slots) == []


def test_releases_a_slot_whatever_the_slot_hold_time_is(tmp_path: Path) -> None:
    assert run_to_end(one_slot(tmp_path, "5"), REPO, "1") == 0
    slots = one_slot(tmp_path, "0")

    # TR-743-1: it exits with an error, and doesn't wait for a slot.
    assert run_to_end(slots, REPO, "2") not in (0, None)
    assert len(reservation_files(slots)) == 1

    # TR-743-1: a release isn't about to use the slot hold time.
    assert run_to_end(slots, "--release", REPO, "1") == 0
    assert reservation_files(slots) == []
