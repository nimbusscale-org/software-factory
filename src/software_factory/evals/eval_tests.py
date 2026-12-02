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
    # How many ablation runs the eval run does of the eval case: as many as its skill
    # runs with --ablation, and none without.
    ablation_runs: int = 0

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
            ablation_runs = case.skill.runs if ablation else 0
            tests += [
                EvalTest(case, SKILL, n, ablation_runs=ablation_runs) for n in numbers
            ]
            if ablation:
                tests += [
                    EvalTest(case, SKILL, n, ablation=True, ablation_runs=ablation_runs)
                    for n in numbers
                ]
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
    case = test.case
    if test.kind == ROLE:
        role = role_runs(case)
        run = await run_role_run(case, role, test.number, services)
        add_run(
            folder,
            start,
            FinishedRoleRun(
                case.name,
                role.reviewer.name,
                test.number,
                role_model(role),
                run,
                runs=role.runs,
            ),
        )
        passed = run.passed
    else:
        skill = skill_runs(case)
        skill_run = await run_skill_run(
            case, test.number, services, ablation=test.ablation
        )
        add_run(
            folder,
            start,
            FinishedSkillRun(
                case.name,
                test.number,
                skill.model,
                skill_run,
                runs=skill.runs,
                ablation_runs=test.ablation_runs,
            ),
        )
        passed = skill_run.passed
    # TR-42. An ablation run's test passes whatever its graders say, since an ablation
    # run only shows whether the eval case tests the factory standards (TR-45).
    if passed or test.ablation:
        return None
    return f"The run didn't pass every grader. See the eval run's {SUMMARY_FILE}."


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
