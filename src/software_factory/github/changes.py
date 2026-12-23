"""The changes a run's end makes on GitHub, each with whether it got through."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.github.api import GitHubError

if TYPE_CHECKING:
    from collections.abc import Awaitable, Sequence


@dataclass(frozen=True)
class GitHubChange:
    # Words that say what the change is, such as "Post the comment on the PR".
    change: str
    # Why the change didn't get through, or None when it did.
    error: GitHubError | None


class GitHubChangesError(GitHubError):
    """One or more of `changes` didn't get through. The message says why."""

    def __init__(self, message: str, changes: Sequence[GitHubChange]) -> None:
        super().__init__(message)
        self.changes = changes


async def make_change(change: str, step: Awaitable[object]) -> GitHubChange:
    """Hands back the change with the GitHubError that kept it from getting through,
    rather than raising it."""
    try:
        await step
    except GitHubError as error:
        return GitHubChange(change, error)
    return GitHubChange(change, None)
