"""The files a run's own work changed, apart from what other people put on its PR's
branch."""

from typing import TYPE_CHECKING

from software_factory.git.run_branch import files_between
from software_factory.loop.job_list import from_json
from software_factory.loop.pushes import last_push

if TYPE_CHECKING:
    from software_factory.loop.run_context import RunContext


async def own_files(context: RunContext) -> frozenset[str]:
    """Each path that the run's work has changed, up to the working copy's last
    commit. It includes the acceptance test files the run took in."""
    copy, on_github = context.working_copy, context.on_github
    if on_github is None:
        return await files_between(copy, copy.start, "HEAD")
    # What the run had put on its PR before, and what isn't on GitHub yet. Everything
    # else on the run branch is someone else's.
    before = from_json(frozenset[str], last_push(context.jobs).get("own_files"))
    return before | await files_between(copy, on_github.run_branch, "HEAD")
