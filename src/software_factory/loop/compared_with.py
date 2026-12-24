from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from software_factory.git.command import CommitId
    from software_factory.loop.protected_files import ChangedProtectedFile


@dataclass(frozen=True)
class ComparedWith:
    """What the check step, and the list of protected files on the run's PR, compare the
    run's work with."""

    # The commit of the default branch that the doc check compares with.
    default_branch: CommitId
    # The commits whose spec items the check of new items' IDs doesn't count as new.
    items_from: Sequence[CommitId]
    # The commit that the protected files are compared with.
    protected_files_from: CommitId
    # The only paths that count as the run's own changes, or None when each one that
    # differs does.
    own_files: Collection[str] | None = None

    def own(
        self, changed: Sequence[ChangedProtectedFile]
    ) -> list[ChangedProtectedFile]:
        """Each of `changed` that counts as the run's own change."""
        files = self.own_files
        return [each for each in changed if files is None or each.file in files]
