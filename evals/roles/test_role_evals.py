"""The role evals (TD-49), with one test for each eval case in this folder.

Run them with `evals/run-role-evals.sh`, which runs them in the SFE.
"""

import asyncio
import os
from pathlib import Path

import pytest
from claude_agent_sdk import query

from software_factory.evals.case import EvalCase, find_cases
from software_factory.evals.eval_run import (
    EvalRunError,
    EvalServices,
    eval_run_summary,
    role_model,
    run_case,
)
from software_factory.evals.summary import (
    SUMMARY_FILE,
    EvalRunSummary,
    add_to_summary,
)
from software_factory.roles.transcripts import RUN_FOLDER, TRANSCRIPTS

ROLE_EVALS = Path(__file__).parent
CASES = find_cases(ROLE_EVALS, ROLE_EVALS.parent / "docs")


@pytest.fixture(scope="module")
def start() -> EvalRunSummary:
    """The eval run's summary before any eval case is added to it."""
    if not TRANSCRIPTS.is_dir():
        pytest.fail(
            "The role evals run in the SFE. Run them with evals/run-role-evals.sh."
        )
    try:
        return eval_run_summary(os.environ)
    except EvalRunError as error:
        pytest.fail(str(error))


@pytest.mark.claude
@pytest.mark.parametrize(
    "case", CASES, ids=[f"{c.folder.parent.name}/{c.folder.name}" for c in CASES]
)
def test_role_eval_case(case: EvalCase, start: EvalRunSummary) -> None:
    services = EvalServices(
        role_query=query, judge_query=query, transcripts=TRANSCRIPTS
    )

    record = asyncio.run(run_case(case, services))
    add_to_summary(RUN_FOLDER, record, role_model(case), start)

    # TR-42.
    assert record.passed_runs == record.runs, (
        f"{record.passed_runs} of {record.runs} times the role ran passed every grader."
        f" See the eval run's {SUMMARY_FILE}."
    )
