"""The check step that FR-160 calls for, and what it tells the implementer and the
owner when it fails."""

import tempfile
from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.working_copy import changed_files, in_copy
from software_factory.loop.contract import (
    OUTPUT_LINES,
    TIME_LIMIT_SECONDS,
    TargetResult,
    end_of,
    listed,
    longest_run,
    run_target,
    start_in_folder,
    wait_for,
    working_copy_folder,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.git.working_copy import WorkingCopy
    from software_factory.loop.acceptance import TakenTests

DOC_CHECK_SCRIPT = ("skills", "standards", "check_docs.py")
# The start of each line the doc check prints for a broken rule. Only these lines fail
# the check step (FR-164).
RULE = "RULE "


class CheckStepError(Exception):
    """The implementer's result still fails the check step after its last try. The
    message says what failed, with its output (FR-162)."""


@dataclass(frozen=True)
class CheckFailure:
    # What failed, as a heading names it, such as "`make check`".
    check: str
    # Sentences on how it failed, such as its exit code, then the end of its output.
    how_it_failed: str


async def check_step(
    working_copy: WorkingCopy, taken: TakenTests | None, factory_plugin: Path
) -> list[CheckFailure]:
    """Each part of the check step that fails on the implementer's committed result
    (FR-160).

    It runs every part, so the implementer gets every failure at once.
    """
    failures = []
    how = await target_failure(working_copy, ("check",))
    if how is not None:
        failures.append(CheckFailure("`make check`", how))
    if taken is not None:
        for file in taken.tests.files:
            how = await target_failure(working_copy, ("test", f"FILE={file}"))
            if how is not None:
                check = f"The acceptance test file `{file}`"
                failures.append(CheckFailure(check, how))
    how = await doc_check_failure(working_copy, factory_plugin)
    if how is not None:
        failures.append(CheckFailure("The doc check", how))
    return failures


async def target_failure(
    working_copy: WorkingCopy, arguments: Sequence[str]
) -> str | None:
    """How `make <arguments>` failed on the last commit, or None when it passed.

    A run that leaves files git doesn't ignore fails (FR-108 for an acceptance test
    file), and the files are put back (FR-109 for one), since the run would otherwise
    commit them with the work. The next part of the check step would also find them,
    and fail for them.
    """
    result = await run_target(arguments, working_copy_folder(working_copy))
    left = await changed_files(working_copy)
    if left:
        await remove_left_files(working_copy)
    if result.exit_code != 0 or left:
        return how_it_failed(result, left)
    return None


async def remove_left_files(working_copy: WorkingCopy) -> None:
    """Puts the working copy back as its last commit has it, apart from the files git
    ignores, such as what the project setup built.
    """
    await in_copy(
        working_copy,
        *("reset", "--hard", "--quiet", "--recurse-submodules", "HEAD"),
    )
    # A second --force, since git otherwise leaves a git repo the make target made,
    # and the next commit's `git add --all` would fail on it.
    await in_copy(working_copy, "clean", "-d", "--force", "--force", "--quiet")


def how_it_failed(result: TargetResult, left: Sequence[str]) -> str:
    if result.exit_code is None:
        ended = f"It ran past its time limit of {TIME_LIMIT_SECONDS / 60:g} minutes."
    elif result.exit_code != 0:
        ended = f"It failed with exit code {result.exit_code}."
    else:
        ended = "It passed."
    if left:
        ended += (
            f" It added or changed files that git doesn't ignore: {listed(left)}. The"
            " run put them back, since it would otherwise commit them with the work."
        )
    return ended + result.output_end


async def doc_check_failure(
    working_copy: WorkingCopy, factory_plugin: Path
) -> str | None:
    """How the doc check failed on the last commit, or None when it passed.

    It runs against the commit the run branch started from, which is on the branch
    the run's PR merges into. A RULE line fails it, and so does a run of the script
    that fails.
    """
    script = factory_plugin.joinpath(*DOC_CHECK_SCRIPT)
    command = ("python3", str(script), "docs", working_copy.start)
    folder = working_copy_folder(working_copy)
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        process = await start_in_folder(
            command, folder, (output, errors), TIME_LIMIT_SECONDS
        )
        code = await wait_for(process, TIME_LIMIT_SECONDS)
        if code != 0:
            return how_it_failed(TargetResult(code, end_of(errors)), [])
        output.seek(0)
        lines = output.read().decode(errors="replace").splitlines()
    rules = [line for line in lines if line.startswith(RULE)]
    if not rules:
        return None
    shown = "\n".join(rules[:OUTPUT_LINES])
    more = len(rules) - OUTPUT_LINES
    if more > 0:
        shown += f"\n... and {more} more RULE lines"
    # A fence longer than any run of backticks in the lines, so none of them ends the
    # block.
    fence = "`" * max(3, longest_run(shown, "`") + 1)
    return (
        f"It printed these RULE lines, each a broken rule:\n\n{fence}\n{shown}\n{fence}"
    )


def failures_text(failures: Sequence[CheckFailure]) -> str:
    """Each failure, under a heading that names it."""
    return "\n\n".join(f"### {f.check}\n\n{f.how_it_failed}" for f in failures)


def retry_message(failures: Sequence[CheckFailure]) -> str:
    """The message that gives the implementer the check step's failures (FR-161)."""
    return (
        "The workflow ran its checks on your result, and these failed, so no review of"
        " it has started. Fix each one, then hand back your result. This message has no"
        " findings, so your result declines none. You can't change an acceptance test"
        " file. Run one with `make test FILE=<path>`.\n\n"
        f"{failures_text(failures)}\n"
    )


def ending_reason(failures: Sequence[CheckFailure], tries: int) -> str:
    """The reason a run ends with when its check step still fails (FR-162)."""
    return (
        "The implementer's result failed the workflow's checks, and still failed them"
        f" after {tries} tries to fix it.\n\n"
        f"{failures_text(failures)}"
    )
