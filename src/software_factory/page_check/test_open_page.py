"""Container tests of what the page check does besides what the acceptance tests in
test_check_page.py check, on pages the tests serve. They skip unless
FACTORY_CONTAINER_TESTS is 1 (CS-540-1)."""

import asyncio
import re
import socket
import time
from typing import TYPE_CHECKING

import pytest

from software_factory.config import CONFIG_FILE
from software_factory.page_check.command import reasons_page_is_broken
from software_factory.test_check_page import VISIBLE, Files, app_at, check_page, page

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.container


def reasons_with_limit(
    files: Files, limit: float, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> list[str]:
    """Makes the page check of an app with the load time limit `limit`."""
    text, count = re.subn(
        r"^load_time_limit_seconds = .*$",
        f"load_time_limit_seconds = {limit}",
        CONFIG_FILE.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert count == 1, "factory.toml doesn't set load_time_limit_seconds once."
    config = folder / f"factory-{limit}.toml"
    config.write_text(text, encoding="utf-8")
    monkeypatch.setattr("software_factory.config.CONFIG_FILE", config)
    with app_at(files) as address:
        return asyncio.run(reasons_page_is_broken(address))


def test_a_page_gets_its_load_time_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    draw = "document.body.innerHTML = '<h1>Example app</h1>'"
    files = {"/": page(f"<body><script>setTimeout(() => {{{draw}}}, 4000)</script>")}

    started = time.monotonic()
    cut_off = reasons_with_limit(files, 1.0, tmp_path, monkeypatch)
    took = time.monotonic() - started
    waited_for = reasons_with_limit(files, 30.0, tmp_path, monkeypatch)
    waited = time.monotonic() - started - took

    # TR-791-2.
    assert len(cut_off) == 1
    assert "shows nothing" in cut_off[0]
    assert waited_for == []
    # TR-791-2: the page check ends once the page shows something.
    assert waited < 25


def test_a_page_whose_code_never_ends_is_broken(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {"/": page(f"{VISIBLE}<script>for (;;);</script>")}

    reasons = reasons_with_limit(files, 2.0, tmp_path, monkeypatch)

    # FR-791-8.
    assert any("shows nothing" in reason for reason in reasons)


@pytest.mark.parametrize(
    "tag",
    [
        '<script type="module" src="/app"></script>',
        '<link rel="stylesheet" href="/app">',
    ],
)
def test_a_file_answered_with_an_html_page_didnt_load(tag: str) -> None:
    ended = check_page({"/": page(f"{VISIBLE}{tag}"), "/app": page(VISIBLE)})

    # FR-791-8: the browser refuses an HTML page in place of a script or a stylesheet.
    assert ended.returncode == 1, ended.stdout + ended.stderr
    # FR-791-9.
    assert "/app" in ended.stdout


def test_a_page_that_goes_on_to_another_address_works() -> None:
    # It takes the browser's connection, and never answers.
    with socket.create_server(("127.0.0.1", 0)) as silent:
        script = f"http://127.0.0.1:{silent.getsockname()[1]}/app.js"
        html = f'<script async src="{script}"></script>'
        first = page(f'{html}<script>location = "/home"</script>')

        ended = check_page({"/": first, "/home": page(VISIBLE)})

    # FR-791-8: a script the browser dropped on the way isn't one that didn't load.
    assert ended.returncode == 0, ended.stdout + ended.stderr


def test_an_address_with_no_answer_is_broken() -> None:
    with app_at({}) as address:
        pass

    # FR-791-8.
    [reason] = asyncio.run(reasons_page_is_broken(address))
    assert "ERR_CONNECTION_REFUSED" in reason
