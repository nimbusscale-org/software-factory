"""The run's job list in the run folder, which records each job of the run (TD-381-4).

Its first line names the run branch. A start line records each new session a role's
job starts, with the session's ID and the folder the role runs in. A finish line
records what each job that finished handed back.
"""

import uuid
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

    from pydantic import TypeAdapter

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


@dataclass(frozen=True)
class JobId:
    kind: JobKind
    # The job's place among the run's jobs of its kind, from 1, in the order `Jobs` is
    # asked to run them.
    count: int


class ListLine(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, validate_by_name=True, serialize_by_alias=True
    )


class RunBranchLine(ListLine):
    line: Literal["run_branch"] = "run_branch"
    run_branch: str


class StartLine(ListLine):
    line: Literal["start"] = "start"
    kind: JobKind
    count: int
    # The new session's ID, which `Jobs.session` picks.
    session_id: str
    # The folder the role runs in, named `copy` in the list. The field's own name is
    # another, since a field named `copy` would shadow BaseModel's method of that name.
    copy_folder: str = Field(alias="copy")


class FinishLine(ListLine):
    line: Literal["finish"] = "finish"
    kind: JobKind
    count: int
    handed_back: dict[str, JsonValue]


type JobListLine = Annotated[
    RunBranchLine | StartLine | FinishLine, Field(discriminator="line")
]


class Jobs:
    """The run's job list, or no list."""

    def __init__(self, path: Path | None = None) -> None:
        """`path` is the run folder's job list, or None to keep no list."""
        self._path = path
        self._counts: Counter[JobKind] = Counter()

    def write_run_branch(self, name: str) -> None:
        self._add(RunBranchLine(run_branch=name))

    async def run[T](
        self,
        kind: JobKind,
        job: Callable[[JobId], Awaitable[T]],
        record: TypeAdapter[T],
    ) -> T:
        """Runs `job` as the next job of `kind`, and adds its finish, with what it
        hands back as `record` dumps it. A job that raises gets no finish.

        The dump uses each field's alias, so the finish loads back with `record`, which
        reads each field by its alias.
        """
        job_id = self._next(kind)
        handed_back = await job(job_id)
        dumped = record.dump_python(handed_back, mode="json", by_alias=True)
        self._add(FinishLine(kind=kind, count=job_id.count, handed_back=dumped))
        return handed_back

    async def run_step(
        self, kind: JobKind, step: Callable[[], Awaitable[object]]
    ) -> None:
        """Runs `step` as the next job of `kind`, a job that hands back nothing, so its
        finish's `handed_back` is empty."""
        job_id = self._next(kind)
        await step()
        self._add(FinishLine(kind=kind, count=job_id.count, handed_back={}))

    def session(self, job: JobId, copy: Path) -> str:
        """Picks the ID of a new session that `job` starts in `copy`, and adds the job's
        start. Hands back the ID."""
        session_id = str(uuid.uuid4())
        self._add(
            StartLine(
                kind=job.kind,
                count=job.count,
                session_id=session_id,
                copy_folder=str(copy),
            )
        )
        return session_id

    def _next(self, kind: JobKind) -> JobId:
        self._counts[kind] += 1
        return JobId(kind, self._counts[kind])

    def _add(self, line: JobListLine) -> None:
        """Adds the line to the end of the list, so a run that stops partway keeps the
        lines written before it."""
        if self._path is None:
            return
        with self._path.open("a", encoding="utf-8") as file:
            file.write(line.model_dump_json() + "\n")
