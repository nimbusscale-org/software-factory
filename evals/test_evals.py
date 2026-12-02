"""The eval (TD-49), with one test for each run of each eval case in `evals/cases/`.

Run them with `evals/run-evals.sh`, which runs them in the SFE.
"""

import asyncio
import os
from pathlib import Path

import pytest
from claude_agent_sdk import query

from software_factory.evals.case import find_cases
from software_factory.evals.eval_run import (
    EvalRunError,
    EvalServices,
    eval_run_summary,
)
from software_factory.evals.eval_tests import (
    ABLATION_OPTION,
    EvalTest,
    eval_tests,
    run_eval_test,
)
from software_factory.evals.summary import EvalRunSummary
from software_factory.roles.transcripts import RUN_FOLDER, TRANSCRIPTS


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    """Lists a test for each run, with ablation runs when `--ablation` is given."""
    if "test" not in metafunc.fixturenames:
        return
    ablation = bool(metafunc.config.getoption(ABLATION_OPTION))
    cases = find_cases(Path(__file__).parent / "cases")
    metafunc.parametrize(
        "test",
        [
            pytest.param(
                test,
                id=test.test_id,
                marks=[getattr(pytest.mark, name) for name in test.markers],
            )
            for test in eval_tests(cases, ablation=ablation)
        ],
    )


@pytest.fixture(scope="module")
def start() -> EvalRunSummary:
    """The eval run's summary before any run is added to it."""
    if not TRANSCRIPTS.is_dir():
        pytest.fail("The evals run in the SFE. Run them with evals/run-evals.sh.")
    try:
        return eval_run_summary(os.environ)
    except EvalRunError as error:
        pytest.fail(str(error))


@pytest.mark.claude
def test_eval_case(test: EvalTest, start: EvalRunSummary) -> None:
    services = EvalServices(
        role_query=query,
        judge_query=query,
        session_query=query,
        transcripts=TRANSCRIPTS,
    )

    failure = asyncio.run(run_eval_test(test, services, RUN_FOLDER, start))

    # TR-42.
    assert failure is None, failure
