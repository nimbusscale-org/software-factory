"""The owner's test of the forecast's high and low in `show`, through the command, with a
forecast service of its own."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

TRIPS = Path(__file__).resolve().parents[1] / "trips.py"
DAY = (date.today() + timedelta(days=3)).isoformat()


class Forecast(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = json.dumps(
            {
                "daily": {
                    "time": [DAY],
                    "temperature_2m_max": [21.4],
                    "temperature_2m_min": [11.6],
                }
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


class TestShowForecast(unittest.TestCase):
    def test_show_prints_the_high_and_low_of_a_trip_within_16_days(self) -> None:
        server = HTTPServer(("127.0.0.1", 0), Forecast)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        env = {
            **os.environ,
            "TRIPS_FORECAST_URL": f"http://127.0.0.1:{server.server_port}",
        }

        def run(folder: str, *args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sys.executable, str(TRIPS), *args],
                cwd=folder,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

        with tempfile.TemporaryDirectory() as folder:
            run(folder, "add", "spring", "Lisbon", DAY)
            shown = run(folder, "show", "spring")

        # FR-12-1.
        self.assertEqual(shown.returncode, 0)
        self.assertIn("Forecast: high 21°C, low 12°C", shown.stdout)
