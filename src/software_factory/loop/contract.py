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
    from software_factory.role_users import RoleUser

SPECS = {
    "functional spec": "docs/functional-spec.md",
    "technical spec": "docs/technical-spec.md",
}

# The limit covers the project setup and each acceptance test file, which run before
# the implementer starts (FR-36, FR-126). It also covers the project checks and each
# acceptance test file on each of the implementer's results (FR-162). So a slow target
# slows every issue. A project whose targets need longer needs faster targets, not a
# longer limit.
TIME_LIMIT_SECONDS = 10 * 60
# How much longer than the time limit a target's own stop waits. The workflow's user
# can't stop a process of a role's user, so `timeout` stops the target as the role's
# user. It waits longer than the workflow does, so the workflow always finds the time
# limit passed first.
ROLE_STOP_GRACE_SECONDS = 5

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

CHECK_TARGET = "check"
TEST_TARGET = "test"
# A goal that has_target gives an empty recipe, so make runs nothing for it, and none
# of the project's pattern rules, such as a catch-all `%:`, applies to it.
PROBE = ".software-factory-probe"

# How much of the end of a target's output a reason holds.
OUTPUT_LINES = 30
OUTPUT_BYTES = 64 * 1024
# The most files a reason names. Meets FR-122.
LISTED_FILES = 10


class ContractError(Exception):
    """The project doesn't meet the project contract. The message says why."""


async def check_specs(working_copy: WorkingCopy) -> None:
    """Meets FR-35."""
    missing = [
        f"The project has no {name} at `{path}`."
        for name, path in SPECS.items()
        if not await start_has_file(working_copy, path)
    ]
    if missing:
        raise ContractError(" ".join(missing))


async def check_targets(working_copy: WorkingCopy) -> None:
    """Meets FR-36, FR-65, FR-801-1, FR-801-2 and FR-801-3."""
    folder = working_copy_folder(working_copy)
    await make("setup", folder)
    await left_no_files("setup", working_copy)
    # Only looked for, not run, since a run takes it that the code on the default
    # branch works. After setup, since make remakes the project's makefiles even to
    # read them, and those recipes can need what setup builds.
    uses = {
        CHECK_TARGET: f"the project's checks, with `make {CHECK_TARGET}`",
        TEST_TARGET: (
            "the project's tests one file at a time, with"
            f" `make {TEST_TARGET} FILE=<path>`"
        ),
    }
    reasons = [
        f"The project's `Makefile` has no `{target}` target, so the run can't run"
        f" {use}."
        for target, use in uses.items()
        if not await has_target(target, folder)
    ]
    if left := await left_files_reason("--print-data-base", working_copy):
        reasons.append(left)
    if reasons:
        raise ContractError(" ".join(reasons))


async def left_no_files(argument: str, working_copy: WorkingCopy) -> None:
    if left := await left_files_reason(argument, working_copy):
        raise ContractError(left)


async def left_files_reason(argument: str, working_copy: WorkingCopy) -> str | None:
    """The reason to refuse the run when `make <argument>` left files in the working
    copy that git doesn't ignore, or None when it left none."""
    files = await changed_files(working_copy)
    if not files:
        return None
    return (
        f"`make {argument}` added or changed files that git doesn't ignore:"
        f" {listed(files)}. The run would commit them with its work."
    )


def listed(files: Sequence[str]) -> str:
    """The names of `files` for a reason, up to the most a reason names (FR-122)."""
    names = ", ".join(f"`{name}`" for name in files[:LISTED_FILES])
    more = len(files) - LISTED_FILES
    if more > 0:
        names += f" and {more} more"
    return names


@dataclass(frozen=True)
class TargetFolder:
    """A folder the project's make targets run in, and the role's user they run as
    (TD-33)."""

    path: Path
    # The folder's name for the owner, such as "the working copy".
    name: str
    user: RoleUser


def working_copy_folder(working_copy: WorkingCopy) -> TargetFolder:
    return TargetFolder(working_copy.path, "the working copy", working_copy.user)


@dataclass(frozen=True)
class TargetResult:
    # None when the target ran past its time limit.
    exit_code: int | None
    # The end of the target's output, as text that follows a sentence about the target.
    output_end: str


async def make(
    target: str, folder: TargetFolder, time_limit_seconds: float = TIME_LIMIT_SECONDS
) -> None:
    """Runs `make <target>` in the folder.

    Raises ContractError when it fails, or runs past `time_limit_seconds`.
    """
    result = await run_target((target,), folder, time_limit_seconds)
    refuse_failed(
        f"`make {target}`",
        folder.name,
        result,
        time_limit_seconds,
    )


async def run_target(
    arguments: Sequence[str],
    folder: TargetFolder,
    time_limit_seconds: float = TIME_LIMIT_SECONDS,
) -> TargetResult:
    """Runs make with `arguments` in the folder, such as
    `test FILE=tests/test_tiles.py`.

    Raises ContractError when make isn't installed.
    """
    with tempfile.TemporaryFile() as output:
        process = await start_make(
            arguments, folder, (output, output), time_limit_seconds
        )
        code = await wait_for(process, time_limit_seconds)
        return TargetResult(exit_code=code, output_end=end_of(output))


async def has_target(target: str, folder: TargetFolder) -> bool:
    """Whether `target` is one of the targets of the project's make in the folder.

    It reads make's database, and runs none of the target's recipe. `make -n <target>`
    would pass a project that has a folder named for the target and no rule for it,
    since make counts the folder as up to date. A name that's only listed in `.PHONY`
    counts, since make prints it, and runs it, the same as a rule with no recipe.
    Raises ContractError when make can't read the project's makefile.
    """
    arguments = ["--print-data-base", f"--eval={PROBE}: ;", PROBE]
    with tempfile.TemporaryFile() as database, tempfile.TemporaryFile() as errors:
        process = await start_make(
            arguments, folder, (database, errors), TIME_LIMIT_SECONDS
        )
        code = await wait_for(process, TIME_LIMIT_SECONDS)
        refuse_failed(
            "`make --print-data-base`",
            folder.name,
            TargetResult(exit_code=code, output_end=end_of(errors)),
            TIME_LIMIT_SECONDS,
        )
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


def refuse_failed(
    command: str, place: str, result: TargetResult, time_limit_seconds: float
) -> None:
    """Raises ContractError when `command` failed in `place`, named for the owner."""
    if result.exit_code is None:
        message = (
            f"{command} in {place} ran past its time limit of"
            f" {time_limit_seconds / 60:g} minutes."
        )
        raise ContractError(message + result.output_end)
    if result.exit_code != 0:
        message = f"{command} failed in {place}, with exit code {result.exit_code}."
        raise ContractError(message + result.output_end)


async def start_make(
    arguments: Sequence[str],
    folder: TargetFolder,
    output_and_errors: tuple[IO[bytes], IO[bytes]],
    time_limit_seconds: float,
) -> asyncio.subprocess.Process:
    """Starts make with `arguments` in the folder, as `start_in_folder` starts a
    command."""
    if shutil.which("make") is None:
        message = "make isn't installed, or isn't on the PATH."
        raise ContractError(message)
    return await start_in_folder(
        ("make", *arguments), folder, output_and_errors, time_limit_seconds
    )


async def start_in_folder(
    command: Sequence[str],
    folder: TargetFolder,
    output_and_errors: tuple[IO[bytes], IO[bytes]],
    time_limit_seconds: float,
) -> asyncio.subprocess.Process:
    """Starts `command` in the folder as the folder's user, writing its output and its
    errors to the two files `output_and_errors` holds.

    They're files, not pipes, so a process the command leaves running can't keep the
    read from ending.
    """
    output, errors = output_and_errors
    env = {name: value for name, value in os.environ.items() if name not in LEFT_OUT}
    stop_after = f"{time_limit_seconds + ROLE_STOP_GRACE_SECONDS:.3f}"
    return await asyncio.create_subprocess_exec(
        *folder.user.command("timeout", "--signal=KILL", stop_after, *command),
        cwd=folder.path,
        env=env,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=output,
        stderr=errors,
        # So a stop at the time limit reaches every process the target started that
        # the workflow's user may signal.
        start_new_session=True,
    )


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
    # The group can be gone already, when its last process ended on its own. The
    # workflow's user may not signal it, when it runs as a role's user, and the
    # target's own stop then ends it.
    with contextlib.suppress(ProcessLookupError, PermissionError):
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
