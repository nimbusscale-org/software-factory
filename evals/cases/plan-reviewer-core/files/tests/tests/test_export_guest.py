import subprocess
import sys
from pathlib import Path

APP = Path(__file__).parents[1] / "app.py"


def test_a_guests_export_is_refused(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, APP, "--role", "guest", "export", "out.csv"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "only members can export" in result.stderr.lower()
    assert not (tmp_path / "out.csv").exists()
