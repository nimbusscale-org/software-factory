"""Runs the comment check's calls on its test set, and counts what they flag."""

import asyncio
import sys
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from software_factory.git.command import GitError, git
from software_factory.loop.code_comments import CodeComment, find_comments
from software_factory.loop.comment_check import (
    CALLS_AT_ONCE,
    CommentChecks,
    check_comment,
    spec_items_at,
)

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.roles.run import Query


class LabeledComment(BaseModel):
    """One entry of the test set."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    id: str
    # The comment's file, as its path in the repo.
    file: str
    commit: str
    # The comment's first and last line in its file at `commit`, counted from 1.
    start: int
    end: int
    kind: Literal["comment", "docstring"]
    # The comment's lines as the file holds them.
    comment: str
    label: Literal["breaks", "holds"]
    # How serious a break is, or None for a comment that breaks no rule.
    severity: Literal["important", "nit"] | None
    note: str
    either_ok: bool | None = None


TEST_SET = TypeAdapter(list[LabeledComment])


async def run_test_set(query: Query, repo: Path, test_set: Path) -> None:
    """Checks each comment of the test set at `test_set` against the git repo at
    `repo`, and prints the counts TR-443-2 gives."""
    entries = read_test_set(test_set)
    # Meets TR-443-3: every comment is cut before the first call.
    comments = [await cut_comment(repo, entry) for entry in entries]
    items = {
        commit: await spec_items_at(repo, commit)
        for commit in dict.fromkeys(entry.commit for entry in entries)
    }
    calls = asyncio.Semaphore(CALLS_AT_ONCE)
    checks = await asyncio.gather(
        *(
            check_comment(query, comment, items[entry.commit], calls)
            for entry, comment in zip(entries, comments, strict=True)
        )
    )
    sys.stdout.writelines(f"{line}\n" for line in counts(entries, checks))


def read_test_set(test_set: Path) -> list[LabeledComment]:
    try:
        return TEST_SET.validate_json(test_set.read_text(encoding="utf-8"))
    except ValidationError as error:
        message = f"{test_set} isn't a test set of the comment check: {error}"
        raise SystemExit(message) from error


async def cut_comment(repo: Path, entry: LabeledComment) -> CodeComment:
    """The entry's comment, with the code around it, from its file at its commit."""
    where = f"lines {entry.start} to {entry.end} of {entry.file} at {entry.commit}"
    try:
        await git("cat-file", "-e", f"{entry.commit}^{{commit}}", cwd=repo)
    except GitError as error:
        message = (
            f"{entry.id}: commit {entry.commit} isn't in the repo at {repo}, such as "
            "in a shallow clone."
        )
        raise SystemExit(message) from error
    try:
        text = await git("show", f"{entry.commit}:{entry.file}", cwd=repo)
    except GitError as error:
        message = f"{entry.id}: {entry.file} isn't in commit {entry.commit}."
        raise SystemExit(message) from error
    lines = text.splitlines()
    if "\n".join(lines[entry.start - 1 : entry.end]) != entry.comment:
        message = f"{entry.id}: the comment's text isn't at {where}."
        raise SystemExit(message)
    found = [
        comment
        for comment in find_comments(entry.file, text)
        if (comment.start, comment.end) == (entry.start, entry.end)
    ]
    if not found:
        message = f"{entry.id}: the comment check finds no comment at {where}."
        raise SystemExit(message)
    return found[0]


def counts(entries: list[LabeledComment], checks: list[CommentChecks]) -> list[str]:
    """Meets TR-443-2."""
    checked = list(zip(entries, checks, strict=True))
    important = [
        (e, c) for e, c in checked if (e.label, e.severity) == ("breaks", "important")
    ]
    holds = [(e, c) for e, c in checked if e.label == "holds"]
    missed = [e.id for e, c in important if not c.flagged]
    flagged_holds = [e.id for e, c in holds if c.flagged]
    disagreed = [c for _, c in checked if len(set(c.flags)) > 1]
    unanswered = sum(answer is None for c in checks for answer in c.answers)
    calls = sum(len(c.answers) for c in checks)
    found = len(important) - len(missed)
    return [
        f"missed breaks/important: {', '.join(missed) or 'none'}",
        f"flagged holds: {', '.join(flagged_holds) or 'none'}",
        f"breaks/important flagged: {found} of {len(important)}",
        f"holds flagged: {len(flagged_holds)} of {len(holds)}",
        f"tries disagreed: {len(disagreed)} of {len(checks)}",
        f"calls with no answer: {unanswered} of {calls}",
        f"cost: ${sum(c.cost_usd for c in checks):.2f}",
    ]
