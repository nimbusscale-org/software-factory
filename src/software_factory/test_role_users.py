"""Container tests of the role users: they run in an SFE built from the change, as the
workflow's user, and skip unless FACTORY_CONTAINER_TESTS is 1 (CS-540-1)."""

import asyncio
import os
import secrets
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.roles.run import CLAUDE_CODE

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

pytestmark = pytest.mark.container

AS_ROLE = "/factory/tools/as-role.sh"
ROLE_USERS = (
    "implementer",
    "quality-reviewer",
    "doc-reviewer",
    "fact-checker",
    "fix-validator",
    "decision-reviewer",
    "planner",
    "plan-reviewer",
)
# Stands in for the GitHub token in the workflow's environment.
PLANTED_VARIABLE = "FACTORY_TEST_PLANTED"


@dataclass(frozen=True)
class Ran:
    exit_code: int
    output: str


def executable(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        pytest.fail(f"{name} isn't on the PATH.")
    return path


def as_role(role_user: str, *command: str, env: Mapping[str, str] | None = None) -> Ran:
    async def run() -> Ran:
        process = await asyncio.create_subprocess_exec(
            executable("bash"),
            *(AS_ROLE, role_user, *command),
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        output, _ = await process.communicate()
        assert process.returncode is not None
        return Ran(process.returncode, output.decode(errors="replace"))

    return asyncio.run(run())


@pytest.fixture
def planted() -> str:
    return secrets.token_hex(16)


@pytest.fixture
def workflow_process(planted: str) -> Iterator[int]:
    """A process of the workflow's user, with the planted value in its environment."""
    env = {**os.environ, PLANTED_VARIABLE: planted}

    async def start() -> asyncio.subprocess.Process:
        return await asyncio.create_subprocess_exec(
            executable("sleep"), "300", env=env, stdin=asyncio.subprocess.DEVNULL
        )

    loop = asyncio.new_event_loop()
    process = loop.run_until_complete(start())
    try:
        # create_subprocess_exec can return before the child has exec'd sleep with env,
        # and until then the child's environ can be empty or lack the planted value.
        environ = Path(f"/proc/{process.pid}/environ")
        deadline = time.monotonic() + 5
        while planted not in environ.read_text(errors="replace"):
            if time.monotonic() > deadline:
                pytest.fail(f"The planted value never showed up in {environ}.")
            time.sleep(0.01)
        yield process.pid
    finally:
        process.kill()
        loop.run_until_complete(process.wait())
        loop.close()


@pytest.mark.parametrize("role_user", ROLE_USERS)
def test_a_role_runs_as_its_own_user(role_user: str) -> None:
    switched = as_role(role_user, "id", "--user", "--name")

    # TR-21, TR-22: the command runs as the role's user (TD-32).
    assert switched.exit_code == 0, switched.output
    assert switched.output.strip() == role_user


@pytest.mark.parametrize("role_user", ROLE_USERS)
def test_a_role_cant_read_the_workflows_process(
    role_user: str, planted: str, workflow_process: int
) -> None:
    environ = Path(f"/proc/{workflow_process}/environ")
    # The workflow's user can read it, so the role's failure below comes from its user.
    assert planted in environ.read_text(errors="replace")

    switched = as_role(role_user, "id", "--user", "--name")
    read = as_role(role_user, "cat", str(environ))

    # TR-21, TR-22: a role's shell can't read the workflow's process, which holds
    # the GitHub token (AD-7).
    assert switched.output.strip() == role_user
    assert read.exit_code != 0
    assert planted not in read.output


@pytest.mark.parametrize("role_user", ROLE_USERS)
@pytest.mark.parametrize(
    "existing",
    [
        Path("/factory/pyproject.toml"),
        # The factory's Python environment, which comes from the image, whatever is
        # mounted at /factory.
        Path("/opt/sfe/venv/pyvenv.cfg"),
    ],
)
def test_a_role_cant_change_the_factory(role_user: str, existing: Path) -> None:
    # A read-only mount refuses the writes for every user, so the test would pass
    # whatever the role's user can do.
    if os.statvfs(existing.parent).f_flag & os.ST_RDONLY:
        pytest.skip(
            f"{existing.parent} is a read-only mount, not the image's own copy."
        )
    mark = f"written-by-{secrets.token_hex(8)}"
    new_file = existing.parent / mark

    switched = as_role(role_user, "id", "--user", "--name")
    created = as_role(role_user, "touch", str(new_file))
    changed = as_role(role_user, "sh", "-c", f"echo {mark} >> {existing}")

    # The commands below fail as the role's user, not because sudo refused them.
    assert switched.output.strip() == role_user
    # AD-12: a role's shell can't change the factory (TD-32).
    assert created.exit_code != 0
    assert not new_file.exists()
    assert changed.exit_code != 0
    assert mark not in existing.read_text()


# Starts Claude Code with the planted token, as the Claude Code a role runs under, and
# reads its command line and its environment while it runs. Its MCP server waits on its
# input, so it runs without calling Claude until the input ends.
READ_CLAUDE_CODES_ENVIRONMENT = (
    'sleep 6 2>/dev/null | CLAUDE_CODE_OAUTH_TOKEN="$1" "$2" mcp serve'
    ' >/dev/null 2>&1 & sleep 3; tr "\\0" " " < "/proc/$!/cmdline";'
    ' cat "/proc/$!/environ"'
)


@pytest.mark.parametrize("role_user", ROLE_USERS)
def test_a_roles_shell_cant_read_claude_codes_token(
    role_user: str, planted: str
) -> None:
    switched = as_role(role_user, "id", "--user", "--name")
    readable = as_role(role_user, "test", "-r", str(CLAUDE_CODE))
    script = ("sh", "-c", READ_CLAUDE_CODES_ENVIRONMENT, "sh")
    read = as_role(role_user, *script, planted, str(CLAUDE_CODE))

    assert switched.output.strip() == role_user
    # Claude Code was running when the shell read its environment.
    assert f"{CLAUDE_CODE} mcp serve" in read.output
    # TR-21, TR-22, TR-50: a role's shell can't read Claude Code's program, so it
    # can't read Claude Code's environment, which holds its token.
    assert readable.exit_code != 0
    assert read.exit_code != 0
    assert planted not in read.output


@pytest.mark.parametrize("role_user", ROLE_USERS)
def test_a_role_gets_a_clean_environment(role_user: str, planted: str) -> None:
    env = {**os.environ, PLANTED_VARIABLE: planted}

    printed = as_role(role_user, "env", env=env)

    # TR-21, TR-22: nothing in the workflow's environment, such as the GitHub token,
    # reaches the role (AD-7).
    assert printed.exit_code == 0, printed.output
    assert planted not in printed.output
    assert PLANTED_VARIABLE not in printed.output
