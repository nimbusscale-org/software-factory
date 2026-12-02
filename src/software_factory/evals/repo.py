"""Building an eval case's repo (TD-39)."""

import asyncio
import os
import shutil
import tempfile
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.evals.case import EvalCaseError
from software_factory.git.command import REPO_ENV_VARS, CommitId, git
from software_factory.git.review_copy import ReviewDiff

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from software_factory.evals.case import EvalCase

# The branch the eval case's script leaves the work before the change on.
MAIN = "main"


@dataclass(frozen=True)
class CaseRepo:
    path: Path
    # From `main` to the last commit of the branch the script leaves checked out.
    diff: ReviewDiff


@asynccontextmanager
async def case_repo(case: EvalCase) -> AsyncIterator[CaseRepo]:
    """The eval case's repo, in a new folder that's removed when the block ends."""
    path = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix="role-eval-"))
    try:
        await place_files(case, path)
        diff = ReviewDiff(
            start=CommitId(await git("rev-parse", MAIN, cwd=path)),
            end=CommitId(await git("rev-parse", "HEAD", cwd=path)),
        )
        if diff.start == diff.end:
            message = (
                f"{case.place_files} left the same commit on {MAIN} and checked out,"
                " so the eval case has no change to review."
            )
            raise EvalCaseError(message)
        yield CaseRepo(path, diff)
    finally:
        await asyncio.to_thread(shutil.rmtree, path, ignore_errors=True)


async def place_files(case: EvalCase, path: Path) -> None:
    """Runs the eval case's script in the empty folder `path`."""
    # Otherwise, run from a git hook, such as the tests the pre-commit hook runs, the
    # script's git commands work in the hook's repo, not in `path`.
    env = {k: v for k, v in os.environ.items() if k not in REPO_ENV_VARS}
    process = await asyncio.create_subprocess_exec(
        "bash",
        str(case.place_files),
        cwd=path,
        env=env,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    output, _ = await process.communicate()
    if process.returncode != 0:
        printed = output.decode(errors="replace").strip()
        message = (
            f"{case.place_files} failed with exit code {process.returncode}: {printed}"
        )
        raise EvalCaseError(message)
