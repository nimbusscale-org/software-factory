"""An eval run's summary, `summary.json` (TD-46)."""

import fcntl
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

SUMMARY_FILE = "summary.json"
SUMMARY_LOCK = "summary.lock"
# The folder beside the summary that keeps each run that has finished in a file of its
# own, named for the run's number. An eval case's record is made again from these files
# each time one of its runs finishes, so it lists its runs in order of their number,
# whatever order they finish in, and the summary holds no run numbers.
RUNS_FOLDER = "runs"
ROLE_RUNS = "role"
SKILL_RUNS = "skill"
ABLATION_PREFIX = "ablation-"


class SummaryModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class JudgeVerdict(SummaryModel):
    """One judge's verdict on whether a grader holds, and the result schema the judge
    hands it back in."""

    # Meets TR-41. Before the verdict, so a judge writes its reason before it decides.
    # With the verdict first, a judge can fail a statement that its own reason shows
    # is true.
    reason: str = Field(description="Why, in one or two sentences.")
    verdict: Literal["pass", "fail"]


class GraderRecord(SummaryModel):
    # The grader's file name in the eval case's `graders/`.
    file: str
    # As it was worded when the eval run judged it (TD-46).
    statement: str
    judges: list[JudgeVerdict]
    held: bool


class RoleRunRecord(SummaryModel):
    """One time the role ran on an eval case."""

    # Whether every grader held. False when the role's job aborted.
    passed: bool
    role_cost_usd: float | None
    judge_cost_usd: float
    role_turns: int | None
    # How long the role's session took, as Claude Code reports it.
    role_duration_ms: int | None
    # Why the role's job aborted, or None when it didn't. The graders aren't judged
    # when it aborted, so `graders` is then empty.
    role_error: str | None
    role_result: JsonValue
    graders: list[GraderRecord]


class SkillGraderRecord(SummaryModel):
    # The grader's file name in the eval case's `graders/skill/`.
    file: str
    # The grader's statement, or a regex grader's pattern, as it was worded when the
    # eval run decided it (TD-46).
    wording: str
    held: bool
    # Empty when no judge was asked, as for a grader checked by code (TD-53).
    judges: list[JudgeVerdict]
    # Why the grader held or failed when no judge was asked, or None when the judges
    # decided it.
    check_reason: str | None


class SkillRunRecord(SummaryModel):
    """One skill run of an eval case."""

    # Whether every grader held. False when the session failed.
    passed: bool
    ablation: bool
    # Each of these three is None when the session sent no result message.
    session_cost_usd: float | None
    session_turns: int | None
    # How long the session took, as Claude Code reports it.
    session_duration_ms: int | None
    judge_cost_usd: float
    # Why the session failed, or None when it ended with success. The graders aren't
    # decided when it failed, so `files` and `graders` are then empty.
    session_error: str | None
    # None when the session sent no last message.
    last_message: str | None
    # The text of each file a grader read, by its path in the eval case's repo, or None
    # when the session left no file there, or left a symlink there that leads out of
    # the repo (TD-46).
    files: dict[str, str | None]
    graders: list[SkillGraderRecord]


class RoleCaseRecord(SummaryModel):
    kind: Literal["role"] = "role"
    name: str
    role: str
    runs: int
    # How many times the role ran on the eval case and passed every grader.
    passed_runs: int
    role_runs: list[RoleRunRecord]


class SkillCaseRecord(SummaryModel):
    kind: Literal["skill"] = "skill"
    name: str
    # `runs` and `passed_runs` leave out the ablation runs.
    runs: int
    passed_runs: int
    ablation_runs: int
    passed_ablation_runs: int
    skill_runs: list[SkillRunRecord]


EvalCaseRecord = Annotated[
    RoleCaseRecord | SkillCaseRecord, Field(discriminator="kind")
]


def role_case_record(
    name: str, role: str, runs: int, role_runs: list[RoleRunRecord]
) -> RoleCaseRecord:
    """The record of an eval case's role runs. `runs` is how many its `case.yaml` asks
    for, so a run whose test failed before it kept its run counts as one that didn't
    pass."""
    return RoleCaseRecord(
        name=name,
        role=role,
        runs=runs,
        passed_runs=sum(r.passed for r in role_runs),
        role_runs=role_runs,
    )


def skill_case_record(
    name: str, skill_runs: list[SkillRunRecord], *, runs: int, ablation_runs: int
) -> SkillCaseRecord:
    """The record of an eval case's skill runs, ablation runs included. Meets TR-45.
    `runs` and `ablation_runs` are how many the eval run asks for, as
    `role_case_record` says."""
    return SkillCaseRecord(
        name=name,
        runs=runs,
        passed_runs=sum(r.passed for r in skill_runs if not r.ablation),
        ablation_runs=ablation_runs,
        passed_ablation_runs=sum(r.passed for r in skill_runs if r.ablation),
        skill_runs=skill_runs,
    )


class EvalRunSummary(SummaryModel):
    # When the eval run started, in ISO 8601, in UTC.
    started_at: str
    # Meets TD-45.
    factory_commit: str
    factory_changes_not_committed: bool
    judge_model: str
    # The model each role in the eval run ran on, by the role's name.
    role_models: dict[str, str]
    # The model each eval case's skill runs ran on, by the eval case's name, since
    # each eval case sets its own.
    skill_models: dict[str, str]
    eval_cases: list[EvalCaseRecord]

    def with_case(self, record: EvalCaseRecord, model: str) -> EvalRunSummary:
        """The summary, with the eval case's record in place of its record of the
        same kind of run, or added when it has none, and the model its runs ran on."""
        models = (
            {"role_models": {**self.role_models, record.role: model}}
            if isinstance(record, RoleCaseRecord)
            else {"skill_models": {**self.skill_models, record.name: model}}
        )
        cases = list(self.eval_cases)
        same = [
            i
            for i, c in enumerate(cases)
            if (c.kind, c.name) == (record.kind, record.name)
        ]
        if same:
            cases[same[0]] = record
        else:
            cases.append(record)
        return self.model_copy(update={**models, "eval_cases": cases})


@dataclass(frozen=True)
class FinishedRoleRun:
    """A role run of an eval case, as its test adds it to the summary."""

    case_name: str
    role: str
    # Counts from 1 among the eval case's role runs.
    number: int
    model: str
    record: RoleRunRecord
    # How many role runs the eval case's `case.yaml` asks for.
    runs: int

    @property
    def file(self) -> Path:
        """Where it's kept in the runs folder."""
        return Path(ROLE_RUNS, self.case_name, f"{self.number}.json")

    def case_record(self, kept: list[Path]) -> RoleCaseRecord:
        """The eval case's record, from the files of each of its role runs kept."""
        ordered = sorted(kept, key=lambda p: int(p.stem))
        runs = [RoleRunRecord.model_validate_json(read(p)) for p in ordered]
        return role_case_record(self.case_name, self.role, self.runs, runs)


@dataclass(frozen=True)
class FinishedSkillRun:
    """A skill run of an eval case, an ablation run or not, as its test adds it to the
    summary."""

    case_name: str
    # Counts from 1 among the eval case's skill runs, with its ablation runs counted
    # apart from the others.
    number: int
    model: str
    record: SkillRunRecord
    # How many skill runs that aren't ablation runs, and how many ablation runs, the
    # eval run asks for of the eval case.
    runs: int
    ablation_runs: int

    @property
    def file(self) -> Path:
        """Where it's kept in the runs folder."""
        prefix = ABLATION_PREFIX if self.record.ablation else ""
        return Path(SKILL_RUNS, self.case_name, f"{prefix}{self.number}.json")

    def case_record(self, kept: list[Path]) -> SkillCaseRecord:
        """The eval case's record, from the files of each of its skill runs kept."""
        # Ablation runs after the others, each kind in order of its number.
        ordered = sorted(
            kept,
            key=lambda p: (
                p.stem.startswith(ABLATION_PREFIX),
                int(p.stem.removeprefix(ABLATION_PREFIX)),
            ),
        )
        runs = [SkillRunRecord.model_validate_json(read(p)) for p in ordered]
        return skill_case_record(
            self.case_name, runs, runs=self.runs, ablation_runs=self.ablation_runs
        )


def add_run(
    folder: Path, start: EvalRunSummary, run: FinishedRoleRun | FinishedSkillRun
) -> None:
    """Keeps the run in the runs folder in `folder`, and puts the eval case's record,
    made from each of its runs kept there, and the model the run ran on, in the summary
    in `folder`. It starts from `start` when `folder` holds no summary.

    Several processes, such as pytest-xdist workers, can add runs to the same summary
    at once. So each holds a lock while it keeps its run, reads the eval case's kept
    runs and the summary, and writes the summary again. Otherwise a record made from
    the runs it saw could replace one that holds a run another worker kept. Each file
    is replaced whole, so it's never left half written.
    """
    with (folder / SUMMARY_LOCK).open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        kept = folder / RUNS_FOLDER / run.file
        kept.parent.mkdir(parents=True, exist_ok=True)
        write_whole(kept, run.record.model_dump_json())
        record = run.case_record(sorted(kept.parent.glob("*.json")))
        path = folder / SUMMARY_FILE
        summary = (
            EvalRunSummary.model_validate_json(read(path)) if path.is_file() else start
        )
        write_whole(
            path, summary.with_case(record, run.model).model_dump_json(indent=2)
        )


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_whole(path: Path, text: str) -> None:
    written = path.with_name(f"{path.name}.new")
    written.write_text(text + "\n", encoding="utf-8")
    written.replace(path)
