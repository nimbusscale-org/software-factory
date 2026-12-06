"""The run folder's job list: the run branch's name, each new session a role's job
starts, and what each job that finishes hands back (TD-381-4)."""

import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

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
    # The job's place among the run's jobs of its kind, from 1, in the order the
    # workflow calls them.
    count: int


@dataclass(frozen=True)
class Done:
    """What a job that hands back nothing hands back."""


def job_record[T](handed_back: type[T], *field_types: object) -> TypeAdapter[T]:
    """The record that dumps and loads what a job of the type `handed_back` hands back.

    `field_types` are the types its fields name that its module imports from other
    modules. Pydantic finds a field's type by its name when it builds the record, and
    a module imports such a type only for type checking, so the module doesn't hold
    the name when it runs.
    """
    record = TypeAdapter(handed_back)
    record.rebuild(
        force=True,
        _types_namespace={getattr(t, "__name__", str(t)): t for t in field_types},
    )
    return record


DONE = TypeAdapter(Done)


class JobListModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, validate_by_name=True, serialize_by_alias=True
    )


class RunBranchLine(JobListModel):
    line: Literal["run_branch"] = "run_branch"
    run_branch: str


class StartLine(JobListModel):
    line: Literal["start"] = "start"
    kind: JobKind
    count: int
    # The ID the workflow gave the session the job starts.
    session_id: str
    # The folder the role runs in. Pydantic's models have a `copy` method of their own.
    copy_path: str = Field(alias="copy")


class FinishLine(JobListModel):
    line: Literal["finish"] = "finish"
    kind: JobKind
    count: int
    handed_back: dict[str, JsonValue]


type JobListLine = Annotated[
    RunBranchLine | StartLine | FinishLine, Field(discriminator="line")
]


class Jobs:
    """The run's job list."""

    def __init__(self, path: Path | None) -> None:
        """`path` is the job list's path, or None to keep no list."""
        self._path = path
        self._counts: dict[JobKind, int] = {}

    def write_run_branch(self, name: str) -> None:
        self._add(RunBranchLine(run_branch=name))

    async def run[T](
        self,
        kind: JobKind,
        job: Callable[[JobId], Awaitable[T]],
        record: TypeAdapter[T],
    ) -> T:
        """Runs `job` as the next job of `kind`, and writes its finish with what it
        hands back, as `record` dumps it. A job that raises gets no finish."""
        count = self._counts.get(kind, 0) + 1
        self._counts[kind] = count
        handed_back = await job(JobId(kind, count))
        # By alias, since Pydantic loads a field that has an alias only by its alias.
        dumped = record.dump_python(handed_back, mode="json", by_alias=True)
        self._add(FinishLine(kind=kind, count=count, handed_back=dumped))
        return handed_back

    def session(self, job: JobId, copy: Path) -> str:
        """Picks the ID of a new session that `job` starts in `copy`, and writes the
        job's start."""
        session_id = str(uuid.uuid4())
        self._add(
            StartLine(
                kind=job.kind,
                count=job.count,
                session_id=session_id,
                copy_path=str(copy),
            )
        )
        return session_id

    def _add(self, line: RunBranchLine | StartLine | FinishLine) -> None:
        if self._path is None:
            return
        with self._path.open("a", encoding="utf-8") as file:
            file.write(line.model_dump_json() + "\n")
