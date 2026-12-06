"""The run folder's job list (TD-381-4), which also has a start line for each new
session a role's job starts."""

import json
import uuid
from collections.abc import Mapping
from typing import TYPE_CHECKING, Literal

from pydantic import TypeAdapter

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

type JobKind = Literal[
    "admission",
    "factory_label",
    "parent_issue_move",
    "issue_move",
    "acceptance_commit",
    "implementer",
    "check_step",
    "comment_check",
    "quality_reviewer",
    "doc_reviewer",
    "fact_checker",
    "fix_validator",
]

# Turns what a job hands back into JSON, as each value's own type gives it, such as a
# model's fields by their aliases, a path as text, and a time in ISO 8601.
HANDED_BACK = TypeAdapter(Mapping[str, object])


class JobList:
    """Adds the job list's lines to its file, one JSON object a line.

    A line's `count` is its job's place among the run's jobs of its kind, counted from
    1. A job that starts a new session has a start line and a finish line, with the
    same count. A finish counts as the finish of its kind's last start when that start
    has none, so the counts hold only while the jobs of one kind run one at a time.
    """

    def __init__(self, path: Path | None) -> None:
        """`path` is the job list's file, or None to keep no list."""
        self._path = path
        self._counts: dict[JobKind, int] = {}
        # Each kind whose last job has a start line and no finish line.
        self._started: set[JobKind] = set()

    def run_branch(self, name: str) -> None:
        self._add({"line": "run_branch", "run_branch": name})

    def start(self, kind: JobKind, copy: Path) -> str:
        """Records that a job of `kind` starts a new session in the folder `copy`, and
        hands back the ID the workflow gives the session."""
        count = self._next(kind)
        self._started.add(kind)
        session_id = str(uuid.uuid4())
        self._add(
            {
                "line": "start",
                "kind": kind,
                "count": count,
                "session_id": session_id,
                "copy": str(copy),
            }
        )
        return session_id

    def finish(self, kind: JobKind, handed_back: Mapping[str, object]) -> None:
        """Records that a job of `kind` finished, and what it handed back.

        It's the job of the last start line of its kind, when that job hasn't finished.
        Otherwise it's a job that started no new session, such as a resume.
        """
        if kind in self._started:
            self._started.remove(kind)
            count = self._counts[kind]
        else:
            count = self._next(kind)
        self._add(
            {
                "line": "finish",
                "kind": kind,
                "count": count,
                "handed_back": HANDED_BACK.dump_python(
                    handed_back, mode="json", by_alias=True
                ),
            }
        )

    def _next(self, kind: JobKind) -> int:
        self._counts[kind] = self._counts.get(kind, 0) + 1
        return self._counts[kind]

    def _add(self, line: dict[str, JsonValue]) -> None:
        """Adds the line at once, so a run that stops partway keeps each line before
        it."""
        if self._path is None:
            return
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(line) + "\n")
