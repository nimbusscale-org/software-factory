"""The checks of the project contract, and the project's make targets."""

import asyncio
import contextlib
import os
import shutil
import signal
import tempfile
from dataclasses import dataclass
from typing import IO, TYPE_CHECKING

from software_factory.git.command import GITHUB_TOKEN_VARIABLES, REPO_ENV_VARS
from software_factory.git.working_copy import changed_files, start_has_file

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.git.working_copy import WorkingCopy

SPECS = {
    "functional spec": "docs/functional-spec.md",
    "technical spec": "docs/technical-spec.md",
}

# Every run waits for both targets before any work starts, so a slow setup or check
# slows every issue. A project whose targets need longer needs a faster setup or
# check, not a longer limit.
TIME_LIMIT_SECONDS = 10 * 60

CLAUDE_TOKEN_VARIABLES = frozenset(
    {"CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"}
)
# A make the workflow itself runs under, such as the one that runs the factory's own
# tests, exports these. The project's make would take its flags, such as -n, which
# only prints a target's commands, so a failing check would pass.
MAKE_VARIABLES = frozenset(
    {
        "MAKEFLAGS",
        "MFLAGS",
        "MAKELEVEL",
        "MAKEOVERRIDES",
        "MAKE_TERMOUT",
        "MAKE_TERMERR",
    }
)
# The targets run the project's own commands, so they get neither Claude Code's token
# nor the GitHub token (AD-7 for the GitHub token).
LEFT_OUT = (
    CLAUDE_TOKEN_VARIABLES | GITHUB_TOKEN_VARIABLES | REPO_ENV_VARS | MAKE_VARIABLES
)

# How much of the end of a target's output a reason holds.
OUTPUT_LINES = 30
OUTPUT_BYTES = 64 * 1024
# The most files a reason names. Meets FR-77.
LISTED_FILES = 10


class ContractError(Exception):
    """The project doesn't meet the project contract. The message says why."""


async def check_contract(working_copy: WorkingCopy) -> None:
    """Meets FR-35, FR-36, FR-37 and FR-38, before the run makes any change."""
    missing = [
        f"The project has no {name} at `{path}`."
        for name, path in SPECS.items()
        if not await start_has_file(working_copy, path)
    ]
    if missing:
        raise ContractError(" ".join(missing))
    for target in ("setup", "check"):
        await make(target, working_copy.path, "the working copy")
        # Checked after each target, so the reason names the one that left them.
        await left_no_files(target, working_copy)


async def left_no_files(target: str, working_copy: WorkingCopy) -> None:
    files = await changed_files(working_copy)
    if not files:
        return
    message = (
        f"`make {target}` added or changed files that git doesn't ignore:"
        f" {listed(files)}. The run would commit them with its work."
    )
    raise ContractError(message)


def listed(files: Sequence[str]) -> str:
    """The names of `files` for a reason, up to the most a reason names (FR-77)."""
    names = ", ".join(f"`{name}`" for name in files[:LISTED_FILES])
    more = len(files) - LISTED_FILES
    if more > 0:
        names += f" and {more} more"
    return names


@dataclass(frozen=True)
class TargetResult:
    # None when the target ran past its time limit.
    exit_code: int | None
    # The end of the target's output, as text that follows a sentence about the target.
    output_end: str


async def make(
    target: str, cwd: Path, place: str, time_limit_seconds: float = TIME_LIMIT_SECONDS
) -> None:
    """Runs `make <target>` in `cwd`, which `place` names for the owner.

    Raises ContractError when it fails, or runs past `time_limit_seconds`.
    """
    result = await run_target((target,), cwd, time_limit_seconds)
    if result.exit_code is None:
        message = (
            f"`make {target}` in {place} ran past its time limit of"
            f" {time_limit_seconds / 60:g} minutes."
        )
        raise ContractError(message + result.output_end)
    if result.exit_code != 0:
        message = (
            f"`make {target}` failed in {place}, with exit code {result.exit_code}."
        )
        raise ContractError(message + result.output_end)


async def run_target(
    arguments: Sequence[str],
    cwd: Path,
    time_limit_seconds: float = TIME_LIMIT_SECONDS,
) -> TargetResult:
    """Runs make with `arguments` in `cwd`, such as `test FILE=tests/test_tiles.py`.

    Raises ContractError when make isn't installed.
    """
    executable = shutil.which("make")
    if executable is None:
        message = "make isn't installed, or isn't on the PATH."
        raise ContractError(message)
    env = {name: value for name, value in os.environ.items() if name not in LEFT_OUT}
    # A file, not a pipe, so a process the target leaves running can't keep the
    # read from ending.
    with tempfile.TemporaryFile() as output:
        process = await asyncio.create_subprocess_exec(
            *(executable, *arguments),
            cwd=cwd,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=output,
            stderr=asyncio.subprocess.STDOUT,
            # So a stop at the time limit stops every process the target started.
            start_new_session=True,
        )
        code = await wait_for(process, time_limit_seconds)
        return TargetResult(exit_code=code, output_end=end_of(output))


async def wait_for(
    process: asyncio.subprocess.Process, time_limit_seconds: float
) -> int | None:
    """The process's exit code, or None when it runs past the time limit."""
    try:
        async with asyncio.timeout(time_limit_seconds):
            return await process.wait()
    except TimeoutError:
        return None
    finally:
        if process.returncode is None:
            stop(process.pid)
            await process.wait()


def stop(process_group: int) -> None:
    # The group can be gone already, when its last process ended on its own.
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process_group, signal.SIGKILL)


def end_of(output: IO[bytes]) -> str:
    """The end of a target's output, as a code block that follows a reason."""
    size = output.seek(0, os.SEEK_END)
    output.seek(max(0, size - OUTPUT_BYTES))
    lines = output.read().decode(errors="replace").splitlines()[-OUTPUT_LINES:]
    if not lines:
        return " It printed nothing."
    text = "\n".join(lines)
    # A fence longer than any run of backticks in the output, so none of it ends
    # the block.
    fence = "`" * max(3, longest_run(text, "`") + 1)
    return f" The end of its output:\n\n{fence}\n{text}\n{fence}"


def longest_run(text: str, character: str) -> int:
    longest = run = 0
    for each in text:
        run = run + 1 if each == character else 0
        longest = max(longest, run)
    return longest
