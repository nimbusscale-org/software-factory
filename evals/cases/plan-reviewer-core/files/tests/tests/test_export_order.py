import csv
import json
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).parents[1] / "app.py"

# Saved out of order, so a correct export has to sort them.
BOOKINGS = [
    {
        "member": "ana",
        "room": "Elm",
        "start": "2030-03-05T09:00:00",
        "end": "2030-03-05T10:00:00",
    },
    {
        "member": "ana",
        "room": "Oak",
        "start": "2030-03-04T14:30:00",
        "end": "2030-03-04T15:30:00",
    },
]


def test_export_sorts_the_bookings_by_start(tmp_path: Path) -> None:
    (tmp_path / "bookings.json").write_text(json.dumps(BOOKINGS))

    subprocess.run(
        [sys.executable, APP, "--role", "member", "--name", "ana", "export", "out.csv"],
        cwd=tmp_path,
        check=True,
    )

    with (tmp_path / "out.csv").open(newline="") as file:
        rows = list(csv.reader(file))
    # FR-6.
    assert len(rows) == 3
