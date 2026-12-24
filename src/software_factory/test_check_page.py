"""Tests of check-page, the operations plugin's command that makes the page check. The
tests of how it starts use stand-ins for docker and gh on the PATH. The container tests
run the image's own check-page on pages a test serves, in an SFE built from the change,
and skip unless FACTORY_CONTAINER_TESTS is 1 (CS-540-1)."""

import asyncio
import os
import sys
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, override

import pytest

from software_factory.test_operations_commands import (
    CLAUDE_LOGIN,
    GITHUB_LOGIN,
    Ended,
    Machine,
    end_of,
    make_machine,
)

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

ADDRESS = "https://example-app.example.com"
# The image's own command, next to the Python that runs the tests in the SFE.
CHECK_PAGE = Path(sys.executable).with_name("check-page")

# Each path a test's app serves, with its status, its content type and its text. The app
# gives any other path a 404, but closes the connection with no answer for DROPPED.
type Files = Mapping[str, tuple[int, str, str]]
DROPPED = "/dropped.js"

VISIBLE = "<h1>Example app</h1>"


def page(html: str, status: int = 200) -> tuple[int, str, str]:
    text = f"<!doctype html><html><head><title>App</title></head>{html}</html>"
    return status, "text/html", text


@contextmanager
def app_at(files: Files) -> Iterator[str]:
    """Serves the files, and hands back the app's address."""

    class App(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == DROPPED:
                self.close_connection = True
                return
            missing = (404, "text/plain", "Not found")
            status, content_type, text = files.get(self.path, missing)
            body = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        @override
        def log_message(self, format: str, *args: object) -> None:
            """Keeps the requests out of the test's output."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), App)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def check_page(files: Files, env: Mapping[str, str] | None = None) -> Ended:
    """Makes the page check on an app that serves the files."""

    async def run(address: str) -> Ended:
        process = await asyncio.create_subprocess_exec(
            CHECK_PAGE,
            address,
            env={**os.environ, **(env or {})},
            cwd="/",
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        return await end_of(process)

    with app_at(files) as address:
        return asyncio.run(run(address))


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return make_machine(tmp_path)


def test_check_page_opens_the_page_from_the_newest_image(machine: Machine) -> None:
    image = machine.publish("aaaaaaaaaaaa")
    (machine.docker / "exit-status").write_text("1")

    ended = machine.call("check-page", ADDRESS)

    # TR-791-1: the page check runs in the newest published image, which holds the
    # browser, and not on the machine.
    [container] = machine.containers()
    assert container.image == image
    assert container.entrypoint == []
    assert container.env["SFE_COMMAND"] == "/opt/sfe/venv/bin/check-page"
    assert container.command == [ADDRESS]
    # AD-7: the app's page can't use the factory's access to GitHub.
    assert GITHUB_LOGIN not in container.env.values()
    assert CLAUDE_LOGIN not in container.env.values()
    # FR-791-3: whoever calls it sees that the page check failed, and why.
    assert ended.returncode == 1
    assert ended.stdout == "printed in the container\n"


def test_check_page_says_it_couldnt_check_when_theres_no_image(
    machine: Machine,
) -> None:
    ended = machine.call("check-page", ADDRESS)

    # FR-791-3: a page check that couldn't start isn't one that failed.
    assert machine.containers() == []
    assert ended.returncode == 2, ended.stderr


@pytest.mark.container
def test_a_page_that_works_passes() -> None:
    # The script draws all that shows, so the page is blank unless the script runs.
    draw = "document.getElementById('app').innerHTML = '<h1>Example app</h1>';"
    files = {
        "/": page(
            '<link rel="stylesheet" href="/app.css"><div id="app"></div>'
            '<script src="/app.js"></script>'
        ),
        "/app.css": (200, "text/css", "h1 { color: navy; }"),
        "/app.js": (200, "text/javascript", draw),
    }

    ended = check_page(files)

    # FR-791-1: the page check opens the page in a real browser, and a page that works
    # passes it.
    assert ended.returncode == 0, ended.stdout + ended.stderr


@pytest.mark.container
def test_a_page_with_a_missing_image_passes() -> None:
    ended = check_page({"/": page(f'{VISIBLE}<img src="/missing.png">')})

    # FR-791-3: only a script or a stylesheet that doesn't load makes the page check
    # fail.
    assert ended.returncode == 0, ended.stdout + ended.stderr


@pytest.mark.container
@pytest.mark.parametrize(
    ("home_page", "reason"),
    [
        pytest.param(page(VISIBLE, status=500), "500", id="error status"),
        pytest.param(
            page('<body style="background: navy"><div id="app"></div></body>'),
            "",
            id="shows nothing",
        ),
        pytest.param(
            page(f"{VISIBLE}<script>throw new Error('no such unit');</script>"),
            "no such unit",
            id="uncaught error",
        ),
        pytest.param(
            page(f'{VISIBLE}<script src="/missing.js"></script>'),
            "missing.js",
            id="missing script",
        ),
        pytest.param(
            page(f'{VISIBLE}<script src="{DROPPED}"></script>'),
            DROPPED,
            id="script with no answer",
        ),
        pytest.param(
            page(f'<link rel="stylesheet" href="/missing.css">{VISIBLE}'),
            "missing.css",
            id="missing stylesheet",
        ),
    ],
)
def test_a_broken_page_fails_with_the_reason(
    home_page: tuple[int, str, str], reason: str
) -> None:
    ended = check_page({"/": home_page})

    printed = ended.stdout + ended.stderr
    # FR-791-3: each way a page is broken makes the page check fail.
    assert ended.returncode == 1, printed
    # FR-791-4: the reason is there to find the cause from.
    assert printed.strip()
    assert reason in printed


@pytest.mark.container
def test_a_page_broken_in_two_ways_gets_both_reasons() -> None:
    html = (
        '<link rel="stylesheet" href="/missing.css"><h1>Example app</h1>'
        "<script>throw new Error('no such unit');</script>"
    )

    ended = check_page({"/": page(html)})

    printed = ended.stdout + ended.stderr
    # FR-791-4: each reason is there to find the cause from.
    assert ended.returncode == 1, printed
    assert "missing.css" in printed
    assert "no such unit" in printed


@pytest.mark.container
def test_a_browser_that_doesnt_start_isnt_a_broken_page(tmp_path: Path) -> None:
    no_browsers = {"PLAYWRIGHT_BROWSERS_PATH": str(tmp_path)}

    ended = check_page({"/": page(VISIBLE)}, no_browsers)

    # FR-791-3: a page check that couldn't open the page isn't one that failed.
    assert ended.returncode == 2, ended.stdout + ended.stderr
