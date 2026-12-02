import json
from typing import TYPE_CHECKING

from software_factory.evals.eval_run import eval_run_summary, role_model
from software_factory.evals.summary import add_to_summary, role_case_record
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

    add_to_summary(
        tmp_path, record, role_model(role_of(case)), eval_run_summary(environment)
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
        add_to_summary(
            folder,
            record.model_copy(update={"name": name}),
            role_model(role_of(case)),
            eval_run_summary(environment),
        )

    summary = json.loads((folder / "summary.json").read_text())
    # TR-39.
    assert [c["name"] for c in summary["eval_cases"]] == [
        "skips-last-item",
        "skips-first-item",
    ]


def test_summary_holds_one_record_of_an_eval_cases_runs_in_order(
    tmp_path: Path,
) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])] * 3)
    judges = FakeJudges(
        {"skips": ["pass"] * 3 + ["fail"] * 3 + ["pass"] * 3, "names": ["pass"] * 9}
    )
    case = skips_case(tmp_path, runs=3)
    record = run_skips_case(case, roles, judges, tmp_path / "t")
    first, second, third = record.role_runs
    environment = {
        "FACTORY_EVAL_STARTED_AT": "2026-12-02T00:40:22Z",
        "FACTORY_EVAL_COMMIT": "88dcd86ab7a8e0b3c1d2e3f4a5b6c7d8e9f0a1b2",
        "FACTORY_EVAL_CHANGES_NOT_COMMITTED": "0",
    }

    # Each role run adds itself as it finishes, in any order.
    for role_run in (third, first, second):
        add_to_summary(
            tmp_path,
            role_case_record(case.name, QUALITY_REVIEWER, 3, [role_run]),
            role_model(role_of(case)),
            eval_run_summary(environment),
        )

    summary = json.loads((tmp_path / "summary.json").read_text())
    [case_record] = summary["eval_cases"]
    # TD-46: one record of the eval case's role runs, counted over all of them, with
    # the runs in order of their number.
    assert (case_record["runs"], case_record["passed_runs"]) == (3, 2)
    assert [r["number"] for r in case_record["role_runs"]] == [1, 2, 3]
    assert [r["passed"] for r in case_record["role_runs"]] == [True, False, True]


def test_run_that_never_added_itself_counts_as_not_passed(tmp_path: Path) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([SKIPS_FINDING])] * 2)
    judges = FakeJudges({"skips": ["pass"] * 6, "names": ["pass"] * 6})
    case = skips_case(tmp_path, runs=2)
    first, third = run_skips_case(case, roles, judges, tmp_path / "t").role_runs
    environment = {
        "FACTORY_EVAL_STARTED_AT": "2026-12-02T00:40:22Z",
        "FACTORY_EVAL_COMMIT": "88dcd86ab7a8e0b3c1d2e3f4a5b6c7d8e9f0a1b2",
        "FACTORY_EVAL_CHANGES_NOT_COMMITTED": "0",
    }

    # Of 3 role runs, run 2's test fails before it adds itself.
    for role_run in (first, third.model_copy(update={"number": 3})):
        add_to_summary(
            tmp_path,
            role_case_record(case.name, QUALITY_REVIEWER, 3, [role_run]),
            role_model(role_of(case)),
            eval_run_summary(environment),
        )

    summary = json.loads((tmp_path / "summary.json").read_text())
    [case_record] = summary["eval_cases"]
    # TD-46: the counts are over the runs the eval run asked for, so the eval case
    # doesn't read as passing every run.
    assert (case_record["runs"], case_record["passed_runs"]) == (3, 2)
    assert [r["number"] for r in case_record["role_runs"]] == [1, 3]
