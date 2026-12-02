"""An eval run's summary, `summary.json` (TD-46)."""

import fcntl
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

if TYPE_CHECKING:
    from pathlib import Path

SUMMARY_FILE = "summary.json"
SUMMARY_LOCK = "summary.lock"


class SummaryModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class JudgeVerdict(SummaryModel):
    """One judge's verdict on whether a grader holds, and the result schema the judge
    hands it back in."""

    # Meets TR-41. Before the verdict, so a judge, which has thinking off, writes its
    # reason before it decides. With the verdict first, judges failed statements that
    # their own reasons showed were true.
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


def skill_case_record(name: str, skill_runs: list[SkillRunRecord]) -> SkillCaseRecord:
    """The record of an eval case's skill runs, ablation runs included. Meets TR-45."""
    runs = [r for r in skill_runs if not r.ablation]
    ablation_runs = [r for r in skill_runs if r.ablation]
    return SkillCaseRecord(
        name=name,
        runs=len(runs),
        passed_runs=sum(r.passed for r in runs),
        ablation_runs=len(ablation_runs),
        passed_ablation_runs=sum(r.passed for r in ablation_runs),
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
        """The summary, with the eval case's record and the model its runs ran on."""
        models = (
            {"role_models": {**self.role_models, record.role: model}}
            if isinstance(record, RoleCaseRecord)
            else {"skill_models": {**self.skill_models, record.name: model}}
        )
        return self.model_copy(
            update={**models, "eval_cases": [*self.eval_cases, record]}
        )


def add_to_summary(
    folder: Path, record: EvalCaseRecord, model: str, start: EvalRunSummary
) -> None:
    """Adds the eval case's record, and the model its runs ran on, to the summary in
    `folder`, or to `start` when `folder` holds no summary.

    Several processes, such as pytest-xdist workers, can add eval cases to the same
    summary at once. So each holds a lock while it reads the summary and writes it
    again, and the summary is replaced whole, so it's never left half written.
    """
    with (folder / SUMMARY_LOCK).open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = folder / SUMMARY_FILE
        summary = (
            EvalRunSummary.model_validate_json(path.read_text(encoding="utf-8"))
            if path.is_file()
            else start
        )
        written = folder / f"{SUMMARY_FILE}.new"
        written.write_text(
            summary.with_case(record, model).model_dump_json(indent=2) + "\n",
            encoding="utf-8",
        )
        written.replace(path)
