import re
from pathlib import Path
from typing import Protocol

import pytest

import software_factory

SHIPPED = Path(software_factory.__file__).with_name("factory.toml")

# The time limits are long, so neither passes unless it's changed. The merge queue wait
# is measured on the wall clock, from when the PR's last check finished. So on a PR that
# auto-merge is on for, it can pass at any value unless `read_wall_clock` is replaced.
# The retry limit is over 0, since at 0 no failed check gets another try, whatever the
# reason it failed.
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
    factory's config. The function it hands back does so again, with the settings it's
    given changed."""

    def set_values(**changed: float) -> None:
        text = SHIPPED.read_text(encoding="utf-8")
        for key, value in {**VALUES, **changed}.items():
            text, count = re.subn(
                rf"^(\[waiting_script\]\n(?:[^\[].*\n|\n)*?{key} = ).*$",
                rf"\g<1>{value}",
                text,
                flags=re.MULTILINE,
            )
            if count != 1:
                message = f"[waiting_script] doesn't set {key} on one line."
                raise ValueError(message)
        config = tmp_path_factory.mktemp("config") / "factory.toml"
        config.write_text(text, encoding="utf-8")
        monkeypatch.setattr("software_factory.config.CONFIG_FILE", config)

    set_values()
    return set_values
