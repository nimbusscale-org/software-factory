"""The run folder's job list: the run's branch, each session a role's job starts or
resumes (TD-381-3), each start of the job that makes the working copy again (TD-744-2),
and what each job hands back when it finishes (TD-381-4), which it gives back to a
resumed run."""

import json
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    TypeAdapter,
    ValidationError,
)

from software_factory.git.command import CommitId
from software_factory.roles.decision_reviewer import DECISION_REVIEWER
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
    "working_copy",
    "implementer",
    "check_step",
    "comment_check",
    "quality_reviewer",
    "doc_reviewer",
    "fact_checker",
    "fix_validator",
    "decision_reviewer",
    "pull_request",
]

# A job's fix request (`StartLine.fix_request`), its kind and its count, which name one
# job only because no two jobs of a kind run at once (TD-527-3).
type JobKey = tuple[str | None, JobKind, int]

ROLE_JOB_KINDS: dict[str, JobKind] = {
    IMPLEMENTER.name: "implementer",
    QUALITY_REVIEWER: "quality_reviewer",
    DOC_REVIEWER: "doc_reviewer",
    FACT_CHECKER: "fact_checker",
    FIX_VALIDATOR: "fix_validator",
    DECISION_REVIEWER: "decision_reviewer",
}


class JobListError(Exception):
    """A resumed run's job list is missing, or doesn't fit its schema (TR-14). The
    message says why."""


class NoFinishError(Exception):
    """`JobList.finished_only` is set, and the next job has no finish."""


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
    # The job's place among the jobs of its kind for its fix request, counted from 1.
    count: int
    # The ID of the fix request the job is for, or None for the issue's work.
    fix_request: str | None
    # The ID of the job's session, or None for a job that no role does.
    session_id: str | None
    # The folder the role runs in, or the one the job makes. Written as `copy`, a name
    # BaseModel's own `copy` method keeps a field from taking.
    copy_path: str = Field(alias="copy")


class FinishLine(JobLine):
    line: Literal["finish"] = "finish"
    kind: JobKind
    count: int
    fix_request: str | None
    handed_back: dict[str, JsonValue]


ANY_LINE: TypeAdapter[RunBranchLine | StartLine | FinishLine] = TypeAdapter(
    Annotated[RunBranchLine | StartLine | FinishLine, Field(discriminator="line")]
)


@dataclass(frozen=True)
class Recorded:
    """The lines a resumed run's job list held as the resume started."""

    run_branch: str
    # The last start of each job.
    starts: dict[JobKey, StartLine]
    finishes: dict[JobKey, FinishLine]


@dataclass(frozen=True)
class NextJob:
    """What a resumed run's job list holds for the next job of a kind."""

    # What the job handed back, or None when it has no finish.
    handed_back: dict[str, JsonValue] | None = None
    # The job's start, when it has one and no finish.
    start: StartLine | None = None


@dataclass
class JobList:
    """Writes the run folder's job list at `path`, or keeps no list when it's None.

    `recorded` is what the list held as a resumed run started, or None for a run that
    isn't resumed.
    """

    path: Path | None
    recorded: Recorded | None = None
    # The ID of the fix request the jobs that come next are for, or None for the issue's
    # work.
    fix_request: str | None = None
    # The ID of the fix request the run's working copy was made again for, when the copy
    # is whole and the run's work wasn't put on its PR since, or None.
    copy_made_for: str | None = None
    # How many jobs of each kind the run has begun for each fix request, a resumed run's
    # finished ones too.
    begun: Counter[tuple[str | None, JobKind]] = field(default_factory=Counter)
    # The jobs that have a start and no finish.
    unfinished_starts: set[JobKey] = field(default_factory=set)
    # Whether `next_job` raises NoFinishError for a job with no finish, so that a
    # stopped continuation's unfinished jobs aren't carried on (FR-744-12).
    finished_only: bool = False

    def run_branch(self, name: str) -> None:
        self._add(RunBranchLine(run_branch=name))

    def next_job(self, kind: JobKind) -> NextJob:
        """What the list held for the next job of `kind` as the resumed run started.

        A job with a finish counts as begun, and adds nothing to the list. Each other
        job adds its lines as in a run that isn't resumed.

        Raises NoFinishError for a job with no finish while `finished_only` is set.
        """
        if self.recorded is None:
            return NextJob()
        key = self._next_key(kind)
        finish = self.recorded.finishes.get(key)
        if finish is not None:
            self._begin(kind)
            return NextJob(handed_back=finish.handed_back)
        if self.finished_only:
            raise NoFinishError
        return NextJob(start=self.recorded.starts.get(key))

    def holds_finish(self, kind: JobKind) -> bool:
        """Whether the list held the finish of the next job of `kind` as the resumed
        run started."""
        return self.finish_held(kind) is not None

    def finish_held(self, kind: JobKind) -> dict[str, JsonValue] | None:
        """What the next job of `kind` handed back, or None when the list held no finish
        of it as the resumed run started. Unlike `next_job`, it doesn't count the job as
        begun."""
        if self.recorded is None:
            return None
        finish = self.recorded.finishes.get(self._next_key(kind))
        return None if finish is None else finish.handed_back

    def on_the_pr(self, fix_request: str) -> bool:
        """Whether the fix request with the ID `fix_request` was done as the resumed run
        started: the list held the finish of putting its change on the run's PR."""
        key: JobKey = (fix_request, "pull_request", 1)
        return self.recorded is not None and key in self.recorded.finishes

    def last_push(self) -> dict[str, JsonValue]:
        """What the last job that put the run's work on its PR handed back, as the
        resumed run started.

        Raises JobListError when the list held no finish of one.
        """
        finishes = [] if self.recorded is None else self.recorded.finishes.values()
        pushes = [line.handed_back for line in finishes if line.kind == "pull_request"]
        if not pushes:
            message = "The job list has no finish of opening the run's PR."
            raise JobListError(message)
        return pushes[-1]

    def last_pushed(self) -> CommitId:
        """The commit that `last_push`'s job pushed."""
        return from_json(CommitId, self.last_push().get("commit"))

    def commits_on_github(self) -> list[CommitId]:
        """Each last commit of the run branch on GitHub that a finish names, as the
        resumed run started."""
        finishes = [] if self.recorded is None else self.recorded.finishes.values()
        names = {"pull_request": "commit", "implementer": "run_branch"}
        found = [
            line.handed_back.get(names[line.kind])
            for line in finishes
            if line.kind in names
        ]
        return [from_json(CommitId, commit) for commit in found if commit is not None]

    def held_job_of(self, fix_request: str) -> bool:
        """Whether the list held a line of a job for the fix request with the ID
        `fix_request` as the resumed run started."""
        if self.recorded is None:
            return False
        keys = (*self.recorded.starts, *self.recorded.finishes)
        return any(key[0] == fix_request for key in keys)

    def started(self, role: str, session_id: str, cwd: Path) -> None:
        """Adds the start of a job of the role named `role`, in the session it starts or
        resumes."""
        self._start(ROLE_JOB_KINDS[role], session_id, cwd)

    def copy_started(self, path: Path) -> None:
        """Adds the start of the job that makes the working copy at `path` again."""
        self.copy_made_for = None
        self._start("working_copy", None, path)

    def _start(self, kind: JobKind, session_id: str | None, cwd: Path) -> None:
        key = self._begin(kind)
        self.unfinished_starts.add(key)
        _, _, count = key
        self._add(
            StartLine(
                kind=kind,
                count=count,
                fix_request=self.fix_request,
                session_id=session_id,
                copy_path=str(cwd),
            )
        )

    def carried_on(self, kind: JobKind) -> None:
        """Counts the next job of `kind`, whose start the list already holds, as begun.
        It carries on the session its start names, so it adds no start of its own."""
        self.unfinished_starts.add(self._begin(kind))

    def finished(self, kind: JobKind, handed_back: dict[str, JsonValue]) -> None:
        """Adds the finish of the job of `kind` that has a start, or else of the next
        job of `kind`, which resumed a session or started none."""
        key = self._last_begun(kind)
        if key in self.unfinished_starts:
            self.unfinished_starts.remove(key)
        else:
            key = self._begin(kind)
        if kind == "working_copy":
            self.copy_made_for = self.fix_request
        _, _, count = key
        self._add(
            FinishLine(
                kind=kind,
                count=count,
                fix_request=self.fix_request,
                handed_back=handed_back,
            )
        )

    def _last_begun(self, kind: JobKind) -> JobKey:
        return self.fix_request, kind, self.begun[self.fix_request, kind]

    def _next_key(self, kind: JobKind) -> JobKey:
        return self.fix_request, kind, self.begun[self.fix_request, kind] + 1

    def _begin(self, kind: JobKind) -> JobKey:
        self.begun[self.fix_request, kind] += 1
        return self._last_begun(kind)

    def _add(self, line: JobLine) -> None:
        if self.path is None:
            return
        with self.path.open("a", encoding="utf-8") as file:
            file.write(line.model_dump_json() + "\n")


def resumed_job_list(path: Path | None) -> JobList:
    """The job list at `path`, for a run that's resumed.

    Raises JobListError when the run folder has no job list, a line doesn't fit its
    schema, or the list names no run branch. A last line that a machine stop cut off
    counts as not written, and is removed, so the next line starts on a line of its
    own.
    """
    if path is None or not path.is_file():
        message = "The run folder has no job list, so the run can't be resumed."
        raise JobListError(message)
    # Bytes, not text, since a stop can cut a line inside a character.
    data = path.read_bytes()
    whole, _, cut_off = data.rpartition(b"\n")
    if cut_off:
        with path.open("r+b") as file:
            file.truncate(len(data) - len(cut_off))
    lines = []
    for number, each in enumerate(whole.split(b"\n") if whole else [], start=1):
        try:
            lines.append(ANY_LINE.validate_json(each))
        except ValidationError as error:
            message = f"Line {number} of the job list doesn't fit its schema: {error}"
            raise JobListError(message) from error
    return JobList(path, recorded_from(lines), copy_made_for=copy_made_for(lines))


def recorded_from(lines: list[RunBranchLine | StartLine | FinishLine]) -> Recorded:
    branches = [line.run_branch for line in lines if isinstance(line, RunBranchLine)]
    if not branches:
        message = "The job list names no run branch."
        raise JobListError(message)
    return Recorded(
        run_branch=branches[0],
        starts={
            (line.fix_request, line.kind, line.count): line
            for line in lines
            if isinstance(line, StartLine)
        },
        finishes={
            (line.fix_request, line.kind, line.count): line
            for line in lines
            if isinstance(line, FinishLine)
        },
    )


def copy_made_for(lines: list[RunBranchLine | StartLine | FinishLine]) -> str | None:
    """`JobList.copy_made_for` for a job list that holds `lines`."""
    for line in reversed(lines):
        if isinstance(line, RunBranchLine):
            continue
        if line.kind == "working_copy":
            # A start with no finish after it means the copy is gone or half made, even
            # when an older copy had a finish.
            return line.fix_request if isinstance(line, FinishLine) else None
        if line.kind == "pull_request":
            return None
    return None


def as_json(value: object) -> JsonValue:
    """`value`, a Pydantic model or a dataclass, as JSON."""
    dumped: JsonValue = TypeAdapter(type(value)).dump_python(value, mode="json")
    return dumped


def from_json[T](kind: type[T], value: JsonValue) -> T:
    """`value`, as `as_json` gives a `kind`.

    Raises JobListError when it doesn't fit, such as a finish that lacks a field its
    job hands back.
    """
    try:
        return TypeAdapter(kind).validate_json(json.dumps(value), by_name=True)
    except ValidationError as error:
        message = (
            f"A finish in the job list doesn't fit what its job hands back: {error}"
        )
        raise JobListError(message) from error
