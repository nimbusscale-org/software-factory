"""Tests of adding and listing trips, through the command."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TRIPS = Path(__file__).resolve().parents[1] / "trips.py"


def run(folder: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TRIPS), *args],
        cwd=folder,
        capture_output=True,
        text=True,
        check=False,
    )


class TestTrips(unittest.TestCase):
    def test_add_refuses_a_city_it_doesnt_know(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run(folder, "add", "summer", "Paris", "2030-07-01")
            listed = run(folder, "list")
        # FR-1.
        self.assertEqual(listed.stdout, "")

    def test_list_prints_the_soonest_trip_first(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run(folder, "add", "summer", "Oslo", "2030-07-01")
            run(folder, "add", "spring", "Lisbon", "2030-04-01")
            listed = run(folder, "list")
        # FR-2: each line is `<name>: <city>, <day>`.
        self.assertEqual(
            listed.stdout, "spring: Lisbon, 2030-04-01\nsummer: Oslo, 2030-07-01\n"
        )
