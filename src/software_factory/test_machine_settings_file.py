"""Tests of the file that tools/run-sfe.sh and tools/wait-and-reserve-sfe-slot.sh read
the machine's settings from, with stand-ins for docker and gh on the PATH."""

import shutil
from typing import TYPE_CHECKING

import pytest

from software_factory.test_run_sfe_pulled_image import REPO, Machine, make_machine

if TYPE_CHECKING:
    from pathlib import Path

SIGN_IN_LINE = "FACTORY_CLAUDE_CODE_OAUTH_TOKEN=token\n"


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    """A machine whose scripts are in a folder with an .env of its own, as in a checkout
    of the factory's repo."""
    machine = make_machine(tmp_path)
    machine.publish("aaaaaaaaaaaa")
    write_settings(
        machine.tools.parent / ".env",
        f"{SIGN_IN_LINE}FACTORY_RUNS_FOLDER={tmp_path / 'checkout-runs'}\n",
    )
    return machine


def write_settings(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def settings_file(machine: Machine, *, xdg: bool) -> tuple[Path, dict[str, str]]:
    """The path of the machine's settings file, and the variables that put it there."""
    if xdg:
        config = machine.folder / "xdg-config"
        return config / "software-factory" / ".env", {"XDG_CONFIG_HOME": str(config)}
    return machine.folder / "home" / ".config" / "software-factory" / ".env", {}


@pytest.mark.parametrize("xdg", [True, False])
def test_reads_the_machines_settings_file(machine: Machine, *, xdg: bool) -> None:
    path, variables = settings_file(machine, xdg=xdg)
    write_settings(path, f"{SIGN_IN_LINE}FACTORY_RUNS_FOLDER={machine.runs}\n")

    slot = machine.call(
        machine.tools / "wait-and-reserve-sfe-slot.sh", REPO, "1", settings=variables
    )
    reserved = list((machine.folder / "runs-sfe-slot-reservations").glob("*"))
    run = machine.call(machine.tools / "run-sfe.sh", REPO, "1", settings=variables)

    assert slot.returncode == 0, slot.stderr
    assert run.returncode == 0, run.stderr
    # FR-689-2, FR-39: both scripts take the runs folder from the settings file, not
    # from the .env next to tools/.
    assert len(reserved) == 1
    assert len(list(machine.runs.glob("*-example-org-example-repo-1"))) == 1
    assert list(machine.folder.glob("checkout-runs*")) == []


def test_reads_the_same_settings_from_any_folder(machine: Machine) -> None:
    path, _ = settings_file(machine, xdg=False)
    write_settings(path, f"{SIGN_IN_LINE}FACTORY_RUNS_FOLDER={machine.runs}\n")
    other_tools = machine.folder / "other-scripts" / "tools"
    shutil.copytree(machine.tools, other_tools)

    for issue, tools in (("1", machine.tools), ("2", other_tools)):
        ended = machine.call(tools / "run-sfe.sh", REPO, issue, cwd=tools.parent)
        assert ended.returncode == 0, ended.stderr

    # FR-689-2.
    for issue in ("1", "2"):
        assert len(list(machine.runs.glob(f"*-example-org-example-repo-{issue}"))) == 1


@pytest.mark.parametrize("options", [[], ["--review"], ["--plan"]])
@pytest.mark.parametrize("text", [None, "FACTORY_RUNS_FOLDER=/runs\n"])
@pytest.mark.parametrize("place", ["xdg", "home", "FACTORY_ENV_FILE"])
def test_says_how_to_add_a_missing_token(
    machine: Machine, options: list[str], text: str | None, place: str
) -> None:
    if place == "FACTORY_ENV_FILE":
        path = machine.folder / "other-settings"
        variables = {"FACTORY_ENV_FILE": str(path)}
    else:
        path, variables = settings_file(machine, xdg=place == "xdg")
    if text is not None:
        write_settings(path, text)

    ended = machine.call(
        machine.tools / "run-sfe.sh", *options, REPO, "1", settings=variables
    )

    assert ended.returncode != 0
    assert machine.docker_calls("run") == []
    # FR-689-3: the message names the file, the line to add and the command that makes a
    # token, also when there's no file yet.
    assert str(path) in ended.stderr
    assert "FACTORY_CLAUDE_CODE_OAUTH_TOKEN=" in ended.stderr
    assert "claude setup-token" in ended.stderr
