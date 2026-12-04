import csv
import json
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).parents[1] / "app.py"


def test_export_writes_a_row_for_each_upcoming_booking(tmp_path: Path) -> None:
    (tmp_path / "bookings.json").write_text(
        json.dumps(
            [
                {
                    "member": "ana",
                    "room": "Oak",
                    "start": "2030-03-04T14:30:00",
                    "end": "2030-03-04T15:30:00",
                }
            ]
        )
    )

    subprocess.run(
        [sys.executable, APP, "--role", "member", "--name", "ana", "export", "out.csv"],
        cwd=tmp_path,
        check=True,
    )

    with (tmp_path / "out.csv").open(newline="") as file:
        rows = list(csv.reader(file))
    # FR-6, FR-4.
    assert rows == [
        ["room", "day", "start", "end"],
        ["Oak", "2030-03-04", "2:30 PM", "3:30 PM"],
    ]
