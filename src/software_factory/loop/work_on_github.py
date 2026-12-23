from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.git.command import GitError
from software_factory.git.working_copy import commit, push
from software_factory.loop.acceptance import put_back, put_back_text

if TYPE_CHECKING:
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.loop.acceptance import TakenTests
    from software_factory.loop.run_end import Ending

LEFT_WHEN_THE_RUN_ENDED = "Changes not yet committed when the run ended"


async def with_work_on_github(
    copy: WorkingCopy, ending: Ending, taken: TakenTests | None
) -> Ending:
    """Pushes the run branch of a run that ends without a PR (FR-34). For a
    continuation, commits and pushes nothing (FR-744-11).

    Hands back `ending`, whose reason then gives each acceptance test file the run put
    back too, and where a run with no PR has its work, or why it isn't on GitHub.
    """
    where = await put_work_on_github(copy, taken) if ending.pull_request is None else ""
    return replace(ending, reason=f"{ending.reason}{put_back_text(taken)}{where}")


async def put_work_on_github(copy: WorkingCopy, taken: TakenTests | None) -> str:
    """Commits and pushes the run's work. Hands back where it is, or why it isn't on
    GitHub, as the end of the run's reason."""
    try:
        # Meets FR-597-1 for changes no result holds.
        if taken is not None:
            await put_back(copy, taken)
        # A role that stops partway, such as at its turn cap, leaves its changes
        # not yet committed. Only a commit puts them on the run branch (FR-34).
        await commit(copy, LEFT_WHEN_THE_RUN_ENDED)
        await push(copy)
    except GitError as error:
        # Meets FR-100.
        return f"\n\nThe run branch couldn't be put on GitHub: {error}"
    # Meets FR-86.
    return f"\n\nThe run's work is on the branch `{copy.run_branch}`."
