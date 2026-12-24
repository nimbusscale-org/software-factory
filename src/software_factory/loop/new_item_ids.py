"""The check of the IDs of the spec items a run's work adds. Meets FR-468-1 and
TD-468-1."""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.working_copy import file_at, head, reading_repo
from software_factory.loop.comment_check import spec_item_texts
from software_factory.loop.contract import SPECS

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.git.command import CommitId
    from software_factory.git.working_copy import WorkingCopy


@dataclass(frozen=True)
class MisnumberedItem:
    spec: str
    item_id: str
    # The form its ID should have, with `<count>` in place of the count.
    form: str


async def misnumbered_items(
    working_copy: WorkingCopy, issue_number: int, earlier: Sequence[CommitId]
) -> list[MisnumberedItem]:
    """Each spec item that the specs define at the working copy's last commit, and not
    at any of the commits `earlier`, whose ID isn't in the issue form for
    `issue_number`.

    An item that moves keeps its ID, so it isn't new.
    """
    last = await head(working_copy)
    async with reading_repo(working_copy) as repo:
        before = {
            item_id for commit in earlier for _, item_id in await item_ids(repo, commit)
        }
        after = await item_ids(repo, last)
    misnumbered = []
    for spec, item_id in after:
        prefix = item_id.split("-", 1)[0]
        in_issue_form = re.fullmatch(rf"{prefix}-{issue_number}-[0-9]+", item_id)
        if item_id not in before and not in_issue_form:
            form = f"{prefix}-{issue_number}-<count>"
            misnumbered.append(MisnumberedItem(spec, item_id, form))
    return misnumbered


async def item_ids(repo: Path, commit: CommitId) -> list[tuple[str, str]]:
    """Each item in the specs as they stood at `commit`, as its spec's path and its
    ID."""
    ids = []
    for spec in SPECS.values():
        text = await file_at(repo, commit, spec)
        if text is not None:
            ids += [(spec, item_id) for item_id in spec_item_texts(text)]
    return ids
