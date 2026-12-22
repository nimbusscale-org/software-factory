"""Tests of which containers tools/wait-and-reserve-sfe-slot.sh counts as SFEs, with a
stand-in for docker on the PATH."""

from typing import TYPE_CHECKING

from software_factory.test_wait_and_reserve_sfe_slot import (
    REPO,
    make_slots,
    reservation_files,
    run_to_end,
    still_waits,
)

if TYPE_CHECKING:
    from pathlib import Path

# 3 SFEs run, and 2 other containers of the image, such as one that runs the waiting
# script. Every container of the image has the label software-factory.version, and only
# an SFE has software-factory.run-folder.
FAKE_DOCKER = """#!/usr/bin/env bash
if [[ "$1" == ps ]]; then
  printf 'c0ffee%06d\\n' 1 2 3
  if [[ "$*" != *label=software-factory.run-folder* ]]; then
    printf 'beef%08d\\n' 1 2
  fi
fi
"""


def test_counts_only_the_containers_that_are_sfes(tmp_path: Path) -> None:
    slots = make_slots(tmp_path, sfes_running=0, FACTORY_SFES_AT_ONCE="4")
    (tmp_path / "bin" / "docker").write_text(FAKE_DOCKER)

    # FR-630-2: 3 SFEs leave one of the 4 slots free, whatever else runs from the image.
    assert run_to_end(slots, REPO, "1") == 0
    # FR-630-2: the 3 SFEs and the slot just given fill all 4.
    assert still_waits(slots, REPO, "2")
    assert len(reservation_files(slots)) == 1
