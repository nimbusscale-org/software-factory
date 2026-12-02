"""The role evals (TD-49), with one test for each eval case in `evals/cases/` that
has role runs.

Run them with `evals/run-role-evals.sh`, which runs them in the SFE.
"""

import asyncio
import os
from pathlib import Path

import pytest
from claude_agent_sdk import query

from software_factory.evals.case import EvalCase, RoleRuns, find_cases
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

CASES = [
    (case, case.role)
    for case in find_cases(Path(__file__).parents[1] / "cases")
    if case.role is not None
]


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
@pytest.mark.parametrize(("case", "role"), CASES, ids=[c.name for c, _ in CASES])
def test_role_eval_case(case: EvalCase, role: RoleRuns, start: EvalRunSummary) -> None:
    services = EvalServices(
        role_query=query,
        judge_query=query,
        session_query=query,
        transcripts=TRANSCRIPTS,
    )

    record = asyncio.run(run_case(case, role, services))
    add_to_summary(RUN_FOLDER, record, role_model(role), start)

    # TR-42.
    assert record.passed_runs == record.runs, (
        f"{record.passed_runs} of {record.runs} times the role ran passed every grader."
        f" See the eval run's {SUMMARY_FILE}."
    )
