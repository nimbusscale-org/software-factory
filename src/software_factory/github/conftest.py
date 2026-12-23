import re
from pathlib import Path
from typing import Protocol

import pytest

import software_factory

SHIPPED = Path(software_factory.__file__).with_name("factory.toml")

# The time limits and the merge queue wait are longer than any test's PR takes, so each
# ends a wait or adds a PR only in a test that sets it. The retry limit is over 0, so a
# failed check that gets no other try is one the script chose not to give it to.
VALUES: dict[str, float] = {
    "time_limit_minutes": 1000,
    "request_time_limit_seconds": 1000,
    "failed_look_limit": 3,
    "merge_queue_wait_minutes": 1000,
    "retry_limit": 2,
}


class SetWaitingScript(Protocol):
    def __call__(self, **changed: float) -> None: ...


@pytest.fixture
def set_waiting_script(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> SetWaitingScript:
    """Gives each of the waiting script's settings its value in VALUES, in a copy of the
    factory's config. A test calls it to change the settings it's about."""

    def set_values(**changed: float) -> None:
        text = SHIPPED.read_text(encoding="utf-8")
        for key, value in {**VALUES, **changed}.items():
            text, count = re.subn(
                rf"^{key} = .*$", f"{key} = {value}", text, flags=re.MULTILINE
            )
            if count != 1:
                message = f"factory.toml doesn't set {key} on one line."
                raise ValueError(message)
        config = tmp_path_factory.mktemp("config") / "factory.toml"
        config.write_text(text, encoding="utf-8")
        monkeypatch.setattr("software_factory.config.CONFIG_FILE", config)

    set_values()
    return set_values
