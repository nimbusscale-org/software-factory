"""Building an eval case's repo (TD-39)."""

import asyncio
import os
import shutil
import tempfile
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.evals.errors import EvalCaseError
from software_factory.git.command import REPO_ENV_VARS, CommitId, git
from software_factory.git.review_copy import ReviewDiff

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from software_factory.evals.case import EvalCase
    from software_factory.role_users import RoleUser

# The branch the eval case's script leaves the work before the change on.
MAIN = "main"
# What an ablation run's script gets, so its repo gets no CLAUDE.md (TD-57).
ABLATION_ARGUMENT = "--ablation"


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


async def place_files(
    case: EvalCase,
    path: Path,
    user: RoleUser | None = None,
    *,
    ablation: bool = False,
) -> None:
    """Runs the eval case's script in the empty folder `path`, as the role's user
    `user`, or as the workflow's user when `user` is None, for an ablation run when
    `ablation` is true."""
    script = ("bash", str(case.place_files), *([ABLATION_ARGUMENT] if ablation else []))
    command = script if user is None else user.command(*script)
    # The script runs git commands, so it gets the environment without REPO_ENV_VARS.
    env = {k: v for k, v in os.environ.items() if k not in REPO_ENV_VARS}
    process = await asyncio.create_subprocess_exec(
        *command,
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
