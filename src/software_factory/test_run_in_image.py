"""Tests of what run-in-image's container gets besides what the acceptance tests in
test_image_browsers.py check, with stand-ins for docker and gh on the PATH."""

import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.git.command import git
from software_factory.test_operations_commands import Machine, make_machine

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return make_machine(tmp_path)


def test_the_container_has_a_worktrees_git_folder(machine: Machine) -> None:
    machine.publish("aaaaaaaaaaaa")
    main = machine.folder / "main checkout"
    main.mkdir()
    # The folder the stand-in machine calls each command from.
    worktree = machine.folder / "elsewhere"

    async def make_worktree() -> None:
        await git("init", cwd=main)
        await git("commit", "--allow-empty", "--message=First", cwd=main)
        await git("worktree", "add", str(worktree), cwd=main)

    asyncio.run(make_worktree())

    ended = machine.call("run-in-image", "make", "setup")

    assert ended.returncode == 0, ended.stderr
    [container] = machine.containers()
    # Bug: git failed in a worktree, since the folder its .git file points to wasn't in
    # the container.
    assert f"--volume={main}/.git:{main}/.git" in container.args
    assert f"--volume={worktree}:{worktree}" in container.args


def test_the_command_gets_stdin(machine: Machine) -> None:
    machine.publish("aaaaaaaaaaaa")

    ended = machine.call("run-in-image", "bash", "-s")

    assert ended.returncode == 0, ended.stderr
    [container] = machine.containers()
    # Bug: a command that reads its stdin got an empty one, and passed without doing
    # anything.
    assert "--interactive" in container.args
