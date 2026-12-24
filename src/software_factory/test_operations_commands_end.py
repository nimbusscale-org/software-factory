"""Tests of how the operations plugin's commands end, and of what they show to other
users of the machine, with stand-ins for docker and gh on the PATH."""

import json
from typing import TYPE_CHECKING

import pytest

from software_factory.test_operations_commands import (
    CLAUDE_LOGIN,
    CONTAINER_COMMANDS,
    GITHUB_LOGIN,
    REPO,
    Machine,
    make_machine,
)

if TYPE_CHECKING:
    from pathlib import Path

COMMANDS = (
    "run-sfe",
    "wait-and-reserve-sfe-slot",
    "run-in-image",
    "check-page",
    *CONTAINER_COMMANDS,
)


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return make_machine(tmp_path)


@pytest.mark.parametrize("command", ["run-sfe", *CONTAINER_COMMANDS])
def test_a_command_ends_as_its_container_does(machine: Machine, command: str) -> None:
    machine.publish("aaaaaaaaaaaa")
    (machine.docker / "exit-status").write_text("7")

    ended = machine.call(command, REPO, "5")

    # AD-689-2: whoever calls the command sees what the image's code printed and its
    # exit status, and nothing else on stdout, such as what the pull prints.
    assert ended.returncode == 7
    assert ended.stdout == "printed in the container\n"
    assert "an error in the container" in ended.stderr


@pytest.mark.parametrize("command", COMMANDS)
def test_nothing_starts_when_the_pull_fails(machine: Machine, command: str) -> None:
    # An image from an earlier pull is on the machine.
    machine.publish("aaaaaaaaaaaa")
    assert machine.call(command, REPO, "5").returncode == 0
    started = len(machine.containers())
    (machine.docker / "published").unlink()

    ended = machine.call(command, REPO, "6")

    # AD-689-2: an image that may not be the newest is never used.
    assert ended.returncode != 0
    assert "can't pull" in ended.stderr
    assert ended.stdout == ""
    assert len(machine.containers()) == started


@pytest.mark.parametrize("command", COMMANDS)
def test_no_token_is_on_a_command_line(machine: Machine, command: str) -> None:
    machine.publish("aaaaaaaaaaaa")

    ended = machine.call(command, REPO, "5")

    assert ended.returncode == 0, ended.stderr
    # FR-689-1: a token reaches a container by its variable's name alone, since other
    # users of the machine can read a command line.
    docker_calls = (machine.docker / "calls").read_text().splitlines()
    shown = json.dumps([json.loads(line)["args"] for line in docker_calls])
    gh_calls = machine.docker / "gh-calls"
    shown += gh_calls.read_text() if gh_calls.exists() else ""
    assert GITHUB_LOGIN not in shown
    assert CLAUDE_LOGIN not in shown


def test_a_page_check_that_root_starts_isnt_a_broken_page(machine: Machine) -> None:
    machine.publish("aaaaaaaaaaaa")
    fake_id = machine.folder / "bin" / "id"
    fake_id.write_text("#!/usr/bin/env bash\necho 0\n")
    fake_id.chmod(0o755)

    ended = machine.call("check-page", "https://example-app.example.com")

    # FR-791-10.
    assert ended.returncode == 2
    assert machine.containers() == []
