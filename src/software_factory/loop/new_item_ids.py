"""The check of the IDs of the spec items a run's work adds. Meets FR-468-1 and
TD-468-1."""

import importlib.util
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.git.working_copy import file_at, head, reading_repo
from software_factory.loop.contract import SPECS

if TYPE_CHECKING:
    from collections.abc import Sequence
    from types import ModuleType

    from software_factory.git.command import CommitId
    from software_factory.git.working_copy import WorkingCopy

DOC_CHECK_SCRIPT = (
    Path(__file__).parents[3]
    / "plugins"
    / "standards"
    / "skills"
    / "standards"
    / "check_docs.py"
)


def load_doc_check() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_docs", DOC_CHECK_SCRIPT)
    if spec is None or spec.loader is None:
        message = f"The doc check script at {DOC_CHECK_SCRIPT} can't be loaded."
        raise ImportError(message)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def doc_check_pattern(name: str) -> re.Pattern[str]:
    """One of the doc check script's patterns, read from the script so the two can't
    drift apart."""
    pattern = getattr(DOC_CHECK, name)
    if not isinstance(pattern, re.Pattern):
        message = f"The doc check script's {name} isn't a pattern."
        raise TypeError(message)
    return pattern


def doc_check_text(name: str) -> str:
    text = getattr(DOC_CHECK, name)
    if not isinstance(text, str):
        message = f"The doc check script's {name} isn't a string."
        raise TypeError(message)
    return text


DOC_CHECK = load_doc_check()
ITEM_START = re.compile(rf"^[ \t>]*\*\*({doc_check_text('IDS')})\.\*\*")
FENCE = doc_check_pattern("FENCE")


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
            ids += [(spec, item_id) for item_id in spec_item_ids(text)]
    return ids


def spec_item_ids(text: str) -> list[str]:
    """The ID of each item a spec's text defines outside its code fences, each once."""
    ids: list[str] = []
    fence = False
    for line in text.splitlines():
        if FENCE.match(line):
            fence = not fence
        elif not fence and (start := ITEM_START.match(line)):
            ids.append(start[1])
    return list(dict.fromkeys(ids))
