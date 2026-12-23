from typing import TYPE_CHECKING

from software_factory.git.command import GitError
from software_factory.git.working_copy import commit, push
from software_factory.loop.acceptance import put_back, put_back_text

if TYPE_CHECKING:
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.loop.acceptance import TakenTests

LEFT_WHEN_THE_RUN_ENDED = "Changes not yet committed when the run ended"


async def with_work_on_github(
    copy: WorkingCopy, reason: str, taken: TakenTests | None, *, continued: bool
) -> str:
    """Pushes the run branch of a run that ends without a PR (FR-34).

    Hands back `reason`, with each acceptance test file the run put back, and where
    the work is or why it isn't on GitHub. When the run is `continued`, commits and
    pushes nothing (FR-744-11), and hands back `reason` as it is.
    """
    if continued:
        return reason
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
        return (
            f"{reason}{put_back_text(taken)}\n\nThe run branch couldn't be put on"
            f" GitHub: {error}"
        )
    # Meets FR-86.
    return (
        f"{reason}{put_back_text(taken)}\n\nThe run's work is on the branch"
        f" `{copy.run_branch}`."
    )
