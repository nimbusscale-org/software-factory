"""The role evals (TD-36), with one test for each eval case in this folder.

Run them with `evals/run-role-evals.sh`, which runs them in the SFE. A test passes when
every time the role ran on its eval case, every grader held. The eval run's summary and
transcripts go in the run folder.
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
from software_factory.evals.summary import SUMMARY_FILE, EvalCaseRecord, EvalRunSummary
from software_factory.roles.transcripts import RUN_FOLDER, TRANSCRIPTS

ROLE_EVALS = Path(__file__).parent
CASES = find_cases(ROLE_EVALS, ROLE_EVALS.parent / "docs")


class EvalRun:
    def __init__(self, summary: EvalRunSummary) -> None:
        self.summary = summary

    def add(self, record: EvalCaseRecord, model: str) -> None:
        """Adds the eval case's record, and writes the summary again, so an eval run
        that stops partway keeps the eval cases that ended."""
        self.summary = self.summary.with_case(record, model)
        self.summary.write(RUN_FOLDER)


@pytest.fixture(scope="module")
def eval_run() -> EvalRun:
    if not TRANSCRIPTS.is_dir():
        pytest.fail(
            "The role evals run in the SFE. Run them with evals/run-role-evals.sh."
        )
    try:
        return EvalRun(eval_run_summary(os.environ))
    except EvalRunError as error:
        pytest.fail(str(error))


@pytest.mark.claude
@pytest.mark.parametrize(
    "case", CASES, ids=[f"{c.folder.parent.name}/{c.folder.name}" for c in CASES]
)
def test_role_eval_case(case: EvalCase, eval_run: EvalRun) -> None:
    services = EvalServices(
        role_query=query, judge_query=query, transcripts=TRANSCRIPTS
    )

    record = asyncio.run(run_case(case, services))
    eval_run.add(record, role_model(case))

    # TR-42.
    assert record.passed_runs == record.runs, (
        f"{record.passed_runs} of {record.runs} times the role ran passed every grader."
        f" See {SUMMARY_FILE} in the run folder."
    )
