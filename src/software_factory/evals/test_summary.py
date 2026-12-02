import json
from typing import TYPE_CHECKING

from software_factory.evals.eval_run import eval_run_summary, role_model
from software_factory.evals.summary import (
    EvalRunSummary,
    FinishedRoleRun,
    FinishedSkillRun,
    RoleCaseRecord,
    RoleRunRecord,
    SkillCaseRecord,
    SkillRunRecord,
    add_run,
    role_case_record,
)
from software_factory.evals.test_eval_run import (
    SKIPS,
    SKIPS_FINDING,
    FakeJudges,
    role_of,
    run_skips_case,
    skips_case,
)
from software_factory.loop.conftest import quality_reviewer_turn
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

CASE = "review-roles-review-clean"
ROLE = "doc reviewer"
OPUS = "claude-opus-5-5"
START = EvalRunSummary(
    started_at="2026-12-02T00:40:22Z",
    factory_commit="88dcd86ab7a8e0b3c1d2e3f4a5b6c7d8e9f0a1b2",
    factory_changes_not_committed=False,
    judge_model="claude-sonnet-5-5",
    role_models={},
    skill_models={},
    eval_cases=[],
)


def role_run(turns: int, *, passed: bool) -> RoleRunRecord:
    """A role run, told apart from the others by its turns."""
    return RoleRunRecord(
        passed=passed,
        role_cost_usd=1.0,
        judge_cost_usd=0.03,
        role_turns=turns,
        role_duration_ms=60000,
        role_error=None,
        role_result={"status": "done"},
        graders=[],
    )


def skill_run() -> SkillRunRecord:
    return SkillRunRecord(
        passed=True,
        ablation=False,
        session_cost_usd=0.5,
        session_turns=12,
        session_duration_ms=60000,
        judge_cost_usd=0.0,
        session_error=None,
        last_message="No problems.",
        files={},
        graders=[],
    )


def read_summary(folder: Path) -> EvalRunSummary:
    return EvalRunSummary.model_validate_json((folder / "summary.json").read_text())


def test_role_runs_added_in_any_order_make_the_eval_cases_record(
    tmp_path: Path,
) -> None:
    runs = [
        role_run(1, passed=True),
        role_run(2, passed=False),
        role_run(3, passed=True),
    ]

    # Each run's test adds it when the run finishes, in any order.
    for number in (3, 1, 2):
        add_run(
            tmp_path,
            START,
            FinishedRoleRun(CASE, ROLE, number, OPUS, runs[number - 1], runs=3),
        )

    summary = read_summary(tmp_path)
    # TR-42, TD-46: one record for the eval case, counted over all its runs, with its
    # runs in order of their number.
    assert summary.eval_cases == [role_case_record(CASE, ROLE, 3, runs)]
    [record] = summary.eval_cases
    assert isinstance(record, RoleCaseRecord)
    assert (record.runs, record.passed_runs) == (3, 2)
    assert summary.role_models == {ROLE: OPUS}


def test_run_whose_test_failed_before_it_was_kept_counts_as_not_passed(
    tmp_path: Path,
) -> None:
    # Runs 1 and 3 of 3 pass, and run 2's test raises before it keeps its run.
    for number in (1, 3):
        add_run(
            tmp_path,
            START,
            FinishedRoleRun(
                CASE, ROLE, number, OPUS, role_run(number, passed=True), runs=3
            ),
        )

    [record] = read_summary(tmp_path).eval_cases
    # Bug: an eval case's record counted only the runs that were kept, so it read
    # as a full pass when a run's test failed before it kept its run.
    assert (record.runs, record.passed_runs) == (3, 2)


def test_eval_cases_role_runs_and_skill_runs_keep_records_of_their_own(
    tmp_path: Path,
) -> None:
    add_run(
        tmp_path,
        START,
        FinishedRoleRun(CASE, ROLE, 1, OPUS, role_run(1, passed=True), runs=2),
    )
    add_run(
        tmp_path,
        START,
        FinishedSkillRun(CASE, 1, "opus", skill_run(), runs=1, ablation_runs=0),
    )
    add_run(
        tmp_path,
        START,
        FinishedRoleRun(CASE, ROLE, 2, OPUS, role_run(2, passed=True), runs=2),
    )

    summary = read_summary(tmp_path)
    role_record, skill_record = summary.eval_cases
    # TD-46: an eval case's record holds one kind of run.
    assert isinstance(role_record, RoleCaseRecord)
    assert isinstance(skill_record, SkillCaseRecord)
    assert [r.role_turns for r in role_record.role_runs] == [1, 2]
    assert (skill_record.runs, skill_record.passed_runs) == (1, 1)


def test_summary_records_the_factory_code_the_eval_run_ran(tmp_path: Path) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])])
    judges = FakeJudges({"skips": ["pass"] * 3, "names": ["pass"] * 3})
    case = skips_case(tmp_path)
    record = run_skips_case(case, roles, judges, tmp_path / "t")
    environment = {
        "FACTORY_EVAL_STARTED_AT": "2026-12-02T00:40:22Z",
        "FACTORY_EVAL_COMMIT": "88dcd86ab7a8e0b3c1d2e3f4a5b6c7d8e9f0a1b2",
        "FACTORY_EVAL_CHANGES_NOT_COMMITTED": "1",
    }

    add_run(
        tmp_path,
        eval_run_summary(environment),
        FinishedRoleRun(
            case.name,
            record.role,
            1,
            role_model(role_of(case)),
            record.role_runs[0],
            runs=1,
        ),
    )

    summary = json.loads((tmp_path / "summary.json").read_text())
    # TD-45.
    assert summary["factory_commit"] == environment["FACTORY_EVAL_COMMIT"]
    assert summary["factory_changes_not_committed"] is True
    # TD-46.
    assert summary["judge_model"] == "claude-sonnet-5-5"
    assert summary["role_models"] == {QUALITY_REVIEWER: "claude-opus-5-5"}
    [case_record] = summary["eval_cases"]
    assert case_record["name"] == "skips-last-item"
    assert case_record["role_runs"][0]["graders"][0]["statement"] == SKIPS
    # TD-46: an eval case's record says which kind of run it holds.
    assert case_record["kind"] == "role"


def test_summary_keeps_the_eval_cases_each_worker_added(tmp_path: Path) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])])
    judges = FakeJudges({"skips": ["pass"] * 3, "names": ["pass"] * 3})
    case = skips_case(tmp_path)
    record = run_skips_case(case, roles, judges, tmp_path / "t")
    environment = {
        "FACTORY_EVAL_STARTED_AT": "2026-12-02T00:40:22Z",
        "FACTORY_EVAL_COMMIT": "88dcd86ab7a8e0b3c1d2e3f4a5b6c7d8e9f0a1b2",
        "FACTORY_EVAL_CHANGES_NOT_COMMITTED": "0",
    }
    folder = tmp_path / "run"
    folder.mkdir()

    # Each call passes a summary that holds no eval case, so the eval cases have to
    # come from the summary already in `folder`.
    for name in ("skips-last-item", "skips-first-item"):
        add_run(
            folder,
            eval_run_summary(environment),
            FinishedRoleRun(
                name,
                record.role,
                1,
                role_model(role_of(case)),
                record.role_runs[0],
                runs=1,
            ),
        )

    summary = json.loads((folder / "summary.json").read_text())
    # TR-39.
    assert [c["name"] for c in summary["eval_cases"]] == [
        "skips-last-item",
        "skips-first-item",
    ]
