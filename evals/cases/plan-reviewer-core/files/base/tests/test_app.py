import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from app import clock


def test_clock_shows_a_time_in_24_hour_form() -> None:
    # FR-4.
    assert clock(datetime(2030, 3, 4, 14, 30)) == "14:30"
    assert clock(datetime(2030, 3, 4, 9, 5)) == "09:05"
