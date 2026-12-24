"""The protected files a run's work changes, and the implementer's reason for each one
(FR-647-2, FR-647-3)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.working_copy import in_copy

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.git.command import CommitId
    from software_factory.git.review_copy import ReviewDiff
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.roles.implementer import ImplementerResult


@dataclass(frozen=True)
class ChangedProtectedFile:
    # The file's path from the repo's root.
    file: str
    # The implementer's reason for the change, or None when its result gives none.
    reason: str | None


def is_protected(path: str, protected_paths: Sequence[str]) -> bool:
    """Meets TD-647-1."""
    return any(
        path.startswith(entry) if entry.endswith("/") else path == entry
        for entry in protected_paths
    )


async def changed_protected_files(
    working_copy: WorkingCopy,
    work: ReviewDiff,
    protected_paths: Sequence[str],
    result: ImplementerResult,
) -> list[ChangedProtectedFile]:
    """Each protected file that `work` changes, with the reason `result` gives for it. A
    blank reason counts as none."""
    if not protected_paths:
        return []
    # With --no-renames, a file renamed away from a protected path counts as changed.
    # With -z, a path is as it is, not quoted the way git quotes a name that has a
    # space or a letter outside ASCII.
    names = await in_copy(
        working_copy,
        *("diff", "--name-only", "-z", "--no-renames", work.start, work.end),
    )
    reasons = {
        change.file: change.reason
        for change in result.protected_files
        if change.reason.strip()
    }
    return [
        ChangedProtectedFile(path, reasons.get(path))
        for path in names.split("\0")
        if path and is_protected(path, protected_paths)
    ]


def no_reason_failure(
    changed: Sequence[ChangedProtectedFile], before: CommitId
) -> str | None:
    """How the check of FR-647-2 failed, or None when it passed. `before` is a commit
    that has the files as they were before the run's work and before anyone else changed
    them on its branch."""
    unexplained = [f"- `{change.file}`" for change in changed if change.reason is None]
    if not unexplained:
        return None
    return (
        "The run's work changes these protected files, and your result gives no reason"
        " for them. Each is a path from the repo's root. List each one in"
        " `protected_files` in your result, with why your change needs to change it,"
        " or undo your own change to the file, and keep any change someone else made to"
        f" it. The commit `{before}` has the files from before any change on this"
        " branch:\n\n" + "\n".join(unexplained)
    )
