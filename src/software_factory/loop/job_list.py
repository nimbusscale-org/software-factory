"""The run folder's job list: the run's branch, each new session a role's job starts
(TD-381-3), and what each job hands back when it finishes (TD-381-4)."""

from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter

from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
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

ROLE_JOB_KINDS: dict[str, JobKind] = {
    IMPLEMENTER.name: "implementer",
    QUALITY_REVIEWER: "quality_reviewer",
    DOC_REVIEWER: "doc_reviewer",
    FACT_CHECKER: "fact_checker",
    FIX_VALIDATOR: "fix_validator",
}


class JobLine(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, validate_by_name=True, serialize_by_alias=True
    )


class RunBranchLine(JobLine):
    line: Literal["run_branch"] = "run_branch"
    run_branch: str


class StartLine(JobLine):
    line: Literal["start"] = "start"
    kind: JobKind
    # The job's place among the run's jobs of its kind, counted from 1.
    count: int
    # The ID the workflow gave the session.
    session_id: str
    # The folder the role runs in. Written as `copy`, a name BaseModel's own `copy`
    # method keeps a field from taking.
    copy_path: str = Field(alias="copy")


class FinishLine(JobLine):
    line: Literal["finish"] = "finish"
    kind: JobKind
    count: int
    handed_back: dict[str, JsonValue]


@dataclass
class JobList:
    """Writes the run folder's job list at `path`, or keeps no list when it's None."""

    path: Path | None
    # How many jobs of each kind the run has begun.
    begun: Counter[JobKind] = field(default_factory=Counter)
    # The kinds of the jobs that have a start and no finish.
    unfinished_starts: set[JobKind] = field(default_factory=set)

    def run_branch(self, name: str) -> None:
        self._add(RunBranchLine(run_branch=name))

    def started(self, role: str, session_id: str, cwd: Path) -> None:
        """Adds the start of a job of the role named `role`, in a new session."""
        kind = ROLE_JOB_KINDS[role]
        self.begun[kind] += 1
        self.unfinished_starts.add(kind)
        self._add(
            StartLine(
                kind=kind,
                count=self.begun[kind],
                session_id=session_id,
                copy_path=str(cwd),
            )
        )

    def finished(self, kind: JobKind, handed_back: dict[str, JsonValue]) -> None:
        """Adds the finish of the job of `kind` that has a start, or else of the next
        job of `kind`, which resumed a session or started none."""
        if kind in self.unfinished_starts:
            self.unfinished_starts.remove(kind)
        else:
            self.begun[kind] += 1
        self._add(
            FinishLine(kind=kind, count=self.begun[kind], handed_back=handed_back)
        )

    def _add(self, line: JobLine) -> None:
        if self.path is None:
            return
        with self.path.open("a", encoding="utf-8") as file:
            file.write(line.model_dump_json() + "\n")


def as_json(value: object) -> JsonValue:
    """`value`, a Pydantic model or a dataclass, as JSON."""
    dumped: JsonValue = TypeAdapter(type(value)).dump_python(value, mode="json")
    return dumped
