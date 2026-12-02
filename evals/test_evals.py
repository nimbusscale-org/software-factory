"""The eval (TD-49), with one test for each eval case in `evals/cases/` and each kind of
run it has.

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
    run_case,
)
from software_factory.evals.eval_tests import ABLATION_OPTION, EvalTest, eval_tests
from software_factory.evals.skill_run import run_skill_case
from software_factory.evals.summary import (
    SUMMARY_FILE,
    EvalCaseRecord,
    EvalRunSummary,
    add_to_summary,
)
from software_factory.roles.transcripts import RUN_FOLDER, TRANSCRIPTS

TESTS = [
    pytest.param(
        test,
        id=test.test_id,
        marks=[getattr(pytest.mark, name) for name in test.markers],
    )
    for test in eval_tests(find_cases(Path(__file__).parent / "cases"))
]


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
@pytest.mark.parametrize("test", TESTS)
def test_eval_case(
    test: EvalTest, start: EvalRunSummary, request: pytest.FixtureRequest
) -> None:
    services = EvalServices(
        role_query=query,
        judge_query=query,
        session_query=query,
        transcripts=TRANSCRIPTS,
    )
    record: EvalCaseRecord
    if test.kind == SKILL:
        assert test.case.skill is not None
        ablation = bool(request.config.getoption(ABLATION_OPTION))
        record = asyncio.run(run_skill_case(test.case, services, ablation=ablation))
        add_to_summary(RUN_FOLDER, record, test.case.skill.model, start)
        runs = "skill runs"
    else:
        assert test.case.role is not None
        record = asyncio.run(run_case(test.case, test.case.role, services))
        add_to_summary(RUN_FOLDER, record, role_model(test.case.role), start)
        runs = "role runs"

    # TR-42. A skill record's counts leave out its ablation runs (TR-45).
    assert record.passed_runs == record.runs, (
        f"{record.passed_runs} of {record.runs} {runs} passed every grader."
        f" See the eval run's {SUMMARY_FILE}."
    )
