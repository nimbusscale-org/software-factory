"""The eval's pytest tests, one for each run of each eval case, what each one does, and
the pytest markers that pick them."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.evals.case import ROLE, SKILL
from software_factory.evals.eval_run import role_model, run_role_run
from software_factory.evals.skill_run import run_skill_run
from software_factory.evals.summary import (
    SUMMARY_FILE,
    FinishedRoleRun,
    FinishedSkillRun,
    RoleRunRecord,
    SkillRunRecord,
    add_run,
)

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from software_factory.evals.case import EvalCase, RoleRuns, RunKind, SkillRuns
    from software_factory.evals.eval_run import EvalServices
    from software_factory.evals.summary import EvalRunSummary

DEFAULT = "default"
ABLATION_OPTION = "--ablation"


@dataclass(frozen=True)
class EvalTest:
    case: EvalCase
    kind: RunKind
    # Counts from 1 among the eval case's runs of the same kind, with its ablation runs
    # counted apart from its other skill runs.
    number: int
    ablation: bool = False

    @property
    def test_id(self) -> str:
        run = f"{self.kind}-ablation" if self.ablation else self.kind
        return f"{self.case.name}[{run}-{self.number}]"

    @property
    def markers(self) -> dict[str, str]:
        """The test's pytest markers, so `-m` picks a group, a kind of run or a role,
        each with what it picks."""
        markers = {tag: f"the eval cases tagged {tag}" for tag in self.case.tags}
        markers[self.kind] = f"each eval case's {self.kind} runs"
        if self.kind == ROLE and self.case.role is not None:
            name = self.case.role.role_name
            markers[name] = f"each eval case's role runs of the {name}"
        if self.kind == self.case.default:
            markers[DEFAULT] = "each eval case's default kind of run"
        return markers


def eval_tests(cases: Iterable[EvalCase], *, ablation: bool) -> list[EvalTest]:
    """A test for each run of each eval case, with its ablation runs when `ablation` is
    true."""
    tests = []
    for case in cases:
        if case.skill is not None:
            numbers = range(1, case.skill.runs + 1)
            tests += [EvalTest(case, SKILL, n) for n in numbers]
            if ablation:
                tests += [EvalTest(case, SKILL, n, ablation=True) for n in numbers]
        if case.role is not None:
            tests += [EvalTest(case, ROLE, n) for n in range(1, case.role.runs + 1)]
    return tests


def eval_markers(tests: Iterable[EvalTest]) -> dict[str, str]:
    """Each marker the tests have, with what it picks, for pytest to register."""
    return {name: text for test in tests for name, text in test.markers.items()}


async def run_eval_test(
    test: EvalTest, services: EvalServices, folder: Path, start: EvalRunSummary
) -> str | None:
    """Does the test's run, and adds it to its eval case's record in the summary in
    `folder`, which starts from `start`. Returns why the test fails, or None when it
    passes."""
    try:
        record = await do_run(test, services)
    except Exception as error:
        # So the record counts a run whose test raised as one that didn't pass.
        add_run(folder, start, finished(test, failed_run(test, error)))
        raise
    add_run(folder, start, finished(test, record))
    # TR-42. An ablation run's test passes whatever its graders say, since an ablation
    # run only shows whether the eval case tests the factory standards (TR-45).
    if record.passed or test.ablation:
        return None
    return f"The run didn't pass every grader. See the eval run's {SUMMARY_FILE}."


async def do_run(
    test: EvalTest, services: EvalServices
) -> RoleRunRecord | SkillRunRecord:
    case = test.case
    if test.kind == ROLE:
        return await run_role_run(case, role_runs(case), test.number, services)
    return await run_skill_run(case, test.number, services, ablation=test.ablation)


def failed_run(test: EvalTest, error: Exception) -> RoleRunRecord | SkillRunRecord:
    """The record of the test's run when its test raised `error` before the run had a
    record of its own."""
    reason = f"The run's test raised {type(error).__name__}: {error}"
    if test.kind == ROLE:
        return RoleRunRecord(
            passed=False,
            role_cost_usd=None,
            judge_cost_usd=0.0,
            role_turns=None,
            role_duration_ms=None,
            role_error=reason,
            role_result=None,
            graders=[],
        )
    return SkillRunRecord(
        passed=False,
        ablation=test.ablation,
        session_cost_usd=None,
        session_turns=None,
        session_duration_ms=None,
        judge_cost_usd=0.0,
        session_error=reason,
        last_message=None,
        files={},
        graders=[],
    )


def finished(
    test: EvalTest, record: RoleRunRecord | SkillRunRecord
) -> FinishedRoleRun | FinishedSkillRun:
    case = test.case
    if isinstance(record, RoleRunRecord):
        role = role_runs(case)
        return FinishedRoleRun(
            case.name, role.reviewer.name, test.number, role_model(role), record
        )
    return FinishedSkillRun(case.name, test.number, skill_runs(case).model, record)


def role_runs(case: EvalCase) -> RoleRuns:
    if case.role is None:
        message = f"The eval case {case.name} has no role runs."
        raise ValueError(message)
    return case.role


def skill_runs(case: EvalCase) -> SkillRuns:
    if case.skill is None:
        message = f"The eval case {case.name} has no skill runs."
        raise ValueError(message)
    return case.skill
