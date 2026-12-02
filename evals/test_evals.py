"""The eval (TD-49), with one test for each run of each eval case in `evals/cases/`.

Run them with `evals/run-evals.sh`, which runs them in the SFE.
"""

import asyncio
import os
from pathlib import Path

import pytest
from claude_agent_sdk import query

from software_factory.evals.case import SKILL, find_cases
from software_factory.evals.eval_run import (
    EvalRunError,
    EvalServices,
    eval_run_summary,
    role_model,
    run_role_run,
)
from software_factory.evals.eval_tests import ABLATION_OPTION, EvalTest, eval_tests
from software_factory.evals.skill_run import case_skill_run, run_skill_once
from software_factory.evals.summary import (
    SUMMARY_FILE,
    EvalRunSummary,
    RoleRunRecord,
    SkillRunRecord,
    add_to_summary,
    role_case_record,
    skill_case_record,
)
from software_factory.roles.transcripts import RUN_FOLDER, TRANSCRIPTS

CASES = Path(__file__).parent / "cases"


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    """Lists a test for each run, here and not in a list at the top of the module,
    since whether there are ablation runs comes from the `--ablation` option."""
    if "test" not in metafunc.fixturenames:
        return
    ablation = bool(metafunc.config.getoption(ABLATION_OPTION))
    metafunc.parametrize(
        "test",
        [
            pytest.param(
                test,
                id=test.test_id,
                marks=[getattr(pytest.mark, name) for name in test.markers],
            )
            for test in eval_tests(find_cases(CASES), ablation=ablation)
        ],
    )


@pytest.fixture(scope="module")
def start() -> EvalRunSummary:
    """The eval run's summary before any eval case is added to it."""
    if not TRANSCRIPTS.is_dir():
        pytest.fail("The evals run in the SFE. Run them with evals/run-evals.sh.")
    try:
        return eval_run_summary(os.environ)
    except EvalRunError as error:
        pytest.fail(str(error))


@pytest.mark.claude
def test_eval_run(
    test: EvalTest, start: EvalRunSummary, request: pytest.FixtureRequest
) -> None:
    services = EvalServices(
        role_query=query,
        judge_query=query,
        session_query=query,
        transcripts=TRANSCRIPTS,
    )
    case = test.case
    run: RoleRunRecord | SkillRunRecord
    if test.kind == SKILL:
        assert case.skill is not None
        skill_run = case_skill_run(case, test.number, ablation=test.ablation)
        run = asyncio.run(run_skill_once(skill_run, services))
        ablation = bool(request.config.getoption(ABLATION_OPTION))
        record = skill_case_record(
            case.name,
            [run],
            runs=case.skill.runs,
            ablation_runs=case.skill.runs if ablation else 0,
        )
        add_to_summary(RUN_FOLDER, record, case.skill.model, start)
    else:
        assert case.role is not None
        run = asyncio.run(run_role_run(case, case.role, test.number, services))
        role_record = role_case_record(
            case.name, case.role.reviewer.name, case.role.runs, [run]
        )
        add_to_summary(RUN_FOLDER, role_record, role_model(case.role), start)

    # TR-42. An ablation run's test passes whatever its graders say, since ablation
    # runs don't decide whether an eval case passes.
    assert test.ablation or run.passed, (
        f"The run didn't pass every grader. See its record in the eval run's"
        f" {SUMMARY_FILE}."
    )
