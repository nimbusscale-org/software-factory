"""Container tests of how the page check judges pages that the tests serve. They skip
unless FACTORY_CONTAINER_TESTS is 1 (CS-540-1)."""

import asyncio
import re
import socket
from typing import TYPE_CHECKING

import pytest

from software_factory.config import CONFIG_FILE
from software_factory.page_check.command import reasons_page_is_broken
from software_factory.test_check_page import VISIBLE, Files, app_at, check_page, page

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.container, pytest.mark.browser]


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

    cut_off = reasons_with_limit(files, 1.0, tmp_path, monkeypatch)
    waited_for = reasons_with_limit(files, 30.0, tmp_path, monkeypatch)

    # TR-791-2.
    assert len(cut_off) == 1
    assert "shows nothing" in cut_off[0]
    assert waited_for == []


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
@pytest.mark.parametrize("content_type", ["text/html", "text/plain"])
def test_a_file_the_browser_refuses_didnt_load(tag: str, content_type: str) -> None:
    ended = check_page({"/": page(f"{VISIBLE}{tag}"), "/app": (200, content_type, "")})

    # FR-791-8.
    assert ended.returncode == 1, ended.stdout + ended.stderr
    # FR-791-9.
    assert "/app" in ended.stdout


@pytest.mark.parametrize("content_type", ["text/html", "text/plain"])
@pytest.mark.parametrize(
    "tag",
    [
        '<script type="module">import "/imported"</script>',
        '<script type="module">import "/imported#part"</script>',
        '<script type="module">import "/imported?v=1#part"</script>',
        '<script type="module" src="/app.js"></script>',
        '<script type="module" src="/app-with-fragment.js"></script>',
        '<script>new Worker("/imported", {type: "module"})</script>',
    ],
)
def test_a_module_the_browser_refuses_didnt_load(tag: str, content_type: str) -> None:
    files = {
        "/": page(f"{VISIBLE}{tag}"),
        "/app.js": (200, "text/javascript", 'import "/imported"'),
        "/app-with-fragment.js": (200, "text/javascript", 'import "/imported#part"'),
        "/imported": (200, content_type, ""),
        "/imported?v=1": (200, content_type, ""),
    }

    ended = check_page(files)

    # FR-791-8.
    assert ended.returncode == 1, ended.stdout + ended.stderr
    # FR-791-9.
    assert "/imported" in ended.stdout


def test_a_file_the_browser_takes_loaded_whatever_its_content_type() -> None:
    draw = "document.body.innerHTML = '<h1>Example app</h1>'"
    # With no doctype, the browser takes a stylesheet of any type from the page's own
    # origin.
    html = (
        '<link rel="stylesheet" href="/app.css"><body><script src="/app.js"></script>'
    )
    files = {
        "/": (200, "text/html", html),
        "/app.css": (200, "text/plain", "h1 { color: navy; }"),
        "/app.js": (200, "text/html", draw),
    }

    ended = check_page(files)

    # FR-791-8.
    assert ended.returncode == 0, ended.stdout + ended.stderr


def test_an_error_page_the_page_goes_on_to_is_broken() -> None:
    files = {
        "/": page('<script>location = "/home"</script>'),
        "/home": page(VISIBLE, status=500),
    }

    ended = check_page(files)

    # FR-791-8, FR-791-9.
    assert ended.returncode == 1, ended.stdout + ended.stderr
    assert "500" in ended.stdout


def test_a_script_asked_for_after_the_load_event_has_to_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # It takes the browser's connection, and never answers.
    with socket.create_server(("127.0.0.1", 0)) as silent:
        script = f"http://127.0.0.1:{silent.getsockname()[1]}/app.js"
        add = (
            "const tag = document.createElement('script');"
            f"tag.src = '{script}'; document.body.append(tag);"
        )
        late = f"onload = () => setTimeout(() => {{{add}}}, 100)"
        files = {"/": page(f"<body>{VISIBLE}<script>{late}</script>")}

        reasons = reasons_with_limit(files, 4.0, tmp_path, monkeypatch)

    # FR-791-8, FR-791-9.
    [reason] = reasons
    assert script in reason


def test_a_shared_worker_that_runs_loaded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The page never goes quiet, so the page check looks for scripts with no answer.
    script = "new SharedWorker('/w.js'); setInterval(() => fetch('/w.js'), 100)"
    files = {
        "/": page(f"{VISIBLE}<script>{script}</script>"),
        "/w.js": (200, "text/javascript", ""),
    }

    reasons = reasons_with_limit(files, 4.0, tmp_path, monkeypatch)

    # FR-791-8.
    assert reasons == []


def test_an_embedded_page_doesnt_break_the_page() -> None:
    embedded = (
        '<script src="/missing.js"></script><script>throw new Error("inside")</script>'
        '<script type="module">import "/refused"</script>'
    )
    files = {
        "/": page(f'{VISIBLE}<iframe src="/embedded"></iframe>'),
        "/embedded": page(embedded),
        "/refused": (200, "text/plain", ""),
    }

    ended = check_page(files)

    # FR-791-8.
    assert ended.returncode == 0, ended.stdout + ended.stderr


@pytest.mark.parametrize(
    "tag",
    [
        '<script>new Worker("/w.js")</script>',
        '<script type="module" src="/w.js#part"></script>',
    ],
)
def test_a_file_that_doesnt_load_gets_one_reason(tag: str) -> None:
    ended = check_page({"/": page(f"{VISIBLE}{tag}")})

    # FR-791-9.
    assert ended.returncode == 1, ended.stdout + ended.stderr
    assert ended.stdout.count("/w.js") == 1


def test_a_module_imported_by_an_address_with_a_fragment_loaded() -> None:
    files = {
        "/": page(f'{VISIBLE}<script type="module">import "/app.js#part"</script>'),
        "/app.js": (200, "text/javascript", ""),
    }

    ended = check_page(files)

    # FR-791-8.
    assert ended.returncode == 0, ended.stdout + ended.stderr


def test_a_page_that_goes_on_to_another_address_works() -> None:
    # It takes the browser's connection, and never answers.
    with socket.create_server(("127.0.0.1", 0)) as silent:
        script = f"http://127.0.0.1:{silent.getsockname()[1]}/app.js"
        html = f'<script async src="{script}"></script>'
        first = page(f'{html}<script>location = "/home"</script>')

        ended = check_page({"/": first, "/home": page(VISIBLE)})

    # FR-791-8.
    assert ended.returncode == 0, ended.stdout + ended.stderr


def test_an_address_with_no_answer_is_broken() -> None:
    with app_at({}) as address:
        pass

    # FR-791-8.
    [reason] = asyncio.run(reasons_page_is_broken(address))
    assert "ERR_CONNECTION_REFUSED" in reason
