"""An eval run's summary, `summary.json` (TD-46)."""

import fcntl
from typing import TYPE_CHECKING, Literal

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

    verdict: Literal["pass", "fail"]
    # Meets TR-41.
    reason: str = Field(description="Why, in one or two sentences.")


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


class EvalCaseRecord(SummaryModel):
    name: str
    role: str
    runs: int
    # How many times the role ran on the eval case and passed every grader.
    passed_runs: int
    role_runs: list[RoleRunRecord]


class EvalRunSummary(SummaryModel):
    # When the eval run started, in ISO 8601, in UTC.
    started_at: str
    # Meets TD-45.
    factory_commit: str
    factory_changes_not_committed: bool
    judge_model: str
    # The model each role in the eval run ran on, by the role's name.
    role_models: dict[str, str]
    eval_cases: list[EvalCaseRecord]

    def with_case(self, record: EvalCaseRecord, model: str) -> EvalRunSummary:
        """The summary, with the eval case's record and the model its role ran on."""
        return self.model_copy(
            update={
                "role_models": {**self.role_models, record.role: model},
                "eval_cases": [*self.eval_cases, record],
            }
        )


def add_to_summary(
    folder: Path, record: EvalCaseRecord, model: str, start: EvalRunSummary
) -> None:
    """Adds the eval case's record, and the model its role ran on, to the summary in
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
