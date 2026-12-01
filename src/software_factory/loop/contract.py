"""The checks of the project contract, and the project's make targets."""

import asyncio
import contextlib
import os
import shutil
import signal
import tempfile
from typing import IO, TYPE_CHECKING

from software_factory.git.command import GITHUB_TOKEN_VARIABLES, REPO_ENV_VARS
from software_factory.git.working_copy import changed_files, start_has_file

if TYPE_CHECKING:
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

TEST_TARGET = "test"
# A goal that has_target gives an empty recipe, so make runs nothing for it, and none
# of the project's pattern rules, such as a catch-all `%:`, applies to it.
PROBE = ".software-factory-probe"

# How much of the end of a target's output a reason holds.
OUTPUT_LINES = 30
OUTPUT_BYTES = 64 * 1024
# The most files a reason names. Meets FR-77.
LISTED_FILES = 10


class ContractError(Exception):
    """The project doesn't meet the project contract. The message says why."""


async def check_contract(working_copy: WorkingCopy) -> None:
    """Meets FR-35, FR-36, FR-37, FR-38 and FR-65, before the run makes any change."""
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
    # Only checked, not run, since `make check` runs every test `make test` runs.
    # After setup, since make remakes the project's makefiles even to read them, and
    # those recipes can need what setup builds.
    if not await has_target(TEST_TARGET, working_copy.path, "the working copy"):
        message = (
            f"The project's `Makefile` has no `{TEST_TARGET}` target, so the run can't"
            f" run the project's tests one file at a time, with"
            f" `make {TEST_TARGET} FILE=<path>`."
        )
        raise ContractError(message)


async def left_no_files(target: str, working_copy: WorkingCopy) -> None:
    files = await changed_files(working_copy)
    if not files:
        return
    listed = ", ".join(f"`{name}`" for name in files[:LISTED_FILES])
    more = len(files) - LISTED_FILES
    if more > 0:
        listed += f" and {more} more"
    message = (
        f"`make {target}` added or changed files that git doesn't ignore: {listed}."
        " The run would commit them with its work."
    )
    raise ContractError(message)


async def make(
    target: str, cwd: Path, place: str, time_limit_seconds: float = TIME_LIMIT_SECONDS
) -> None:
    """Runs `make <target>` in `cwd`, which `place` names for the owner.

    Raises ContractError when it fails, or runs past `time_limit_seconds`.
    """
    command = f"`make {target}`"
    # A file, not a pipe, so a process the target leaves running can't keep the
    # read from ending.
    with tempfile.TemporaryFile() as output:
        process = await start_make([target], cwd, output, output)
        await finish(process, f"{command} in {place}", output, time_limit_seconds)
        if process.returncode != 0:
            message = (
                f"{command} failed in {place}, with exit code {process.returncode}."
            )
            raise ContractError(message + end_of(output))


async def has_target(target: str, cwd: Path, place: str) -> bool:
    """Whether `target` is one of the targets of the project's make in `cwd`.

    It reads make's database, and runs none of the target's recipe. `make -n <target>`
    would pass a project that has a folder named for the target and no rule for it,
    since make counts the folder as up to date. A name that's only listed in `.PHONY`
    counts, since make prints it, and runs it, the same as a rule with no recipe.
    Raises ContractError when make can't read the project's makefile.
    """
    command = "`make --print-data-base`"
    arguments = ["--print-data-base", f"--eval={PROBE}: ;", PROBE]
    with tempfile.TemporaryFile() as database, tempfile.TemporaryFile() as errors:
        process = await start_make(arguments, cwd, database, errors)
        await finish(process, f"{command} in {place}", errors, TIME_LIMIT_SECONDS)
        if process.returncode != 0:
            message = (
                f"{command} failed in {place}, with exit code {process.returncode}."
            )
            raise ContractError(message + end_of(errors))
        database.seek(0)
        lines = database.read().decode(errors="replace").splitlines()
    return target in targets_in(lines)


def targets_in(database: list[str]) -> set[str]:
    """The names of the targets in make's printed database."""
    targets = set()
    in_files = False
    previous = ""
    for line in database:
        if line == "# Files":
            in_files = True
        elif line.startswith("# files hash-table stats"):
            in_files = False
        # make prints this line above a file it has no rule for, such as a
        # prerequisite that's only a file.
        elif in_files and previous != "# Not a target:":
            name, colon, rest = line.partition(":")
            # A target's own variable, as in `test: FILE := all`, comes on a line of
            # its own, and isn't a rule.
            is_rule = colon and name and "=" not in rest
            if is_rule and not line.startswith(("#", "\t")):
                targets.update(name.split())
        previous = line
    return targets


async def start_make(
    arguments: list[str], cwd: Path, output: IO[bytes], errors: IO[bytes]
) -> asyncio.subprocess.Process:
    executable = shutil.which("make")
    if executable is None:
        message = "make isn't installed, or isn't on the PATH."
        raise ContractError(message)
    env = {name: value for name, value in os.environ.items() if name not in LEFT_OUT}
    return await asyncio.create_subprocess_exec(
        *(executable, *arguments),
        cwd=cwd,
        env=env,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=output,
        stderr=errors,
        # So a stop at the time limit stops every process the target started.
        start_new_session=True,
    )


async def finish(
    process: asyncio.subprocess.Process,
    command: str,
    errors: IO[bytes],
    time_limit_seconds: float,
) -> None:
    """Waits for the make that `command` names for the owner to end.

    Raises ContractError, with the end of `errors`, when it runs past
    `time_limit_seconds`.
    """
    try:
        async with asyncio.timeout(time_limit_seconds):
            await process.wait()
    except TimeoutError:
        message = (
            f"{command} ran past its time limit of {time_limit_seconds / 60:g} minutes."
        )
        raise ContractError(message + end_of(errors)) from None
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
