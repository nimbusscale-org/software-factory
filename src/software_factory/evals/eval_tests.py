"""The eval's pytest tests, one for each run of each eval case, and the pytest markers
that pick them."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.evals.case import ROLE, SKILL

if TYPE_CHECKING:
    from collections.abc import Iterable

    from software_factory.evals.case import EvalCase, RunKind

DEFAULT = "default"
ABLATION_OPTION = "--ablation"


@dataclass(frozen=True)
class EvalTest:
    """One run of an eval case. Each run is a test of its own, so pytest-xdist's
    workers take runs from one queue, and an eval case's runs can go at once."""

    case: EvalCase
    kind: RunKind
    # Counts from 1 among the eval case's runs of the same kind, ablation runs apart.
    number: int
    ablation: bool = False

    @property
    def test_id(self) -> str:
        run = f"{self.kind}-ablation" if self.ablation else self.kind
        return f"{self.case.name}[{run}-{self.number}]"

    @property
    def markers(self) -> dict[str, str]:
        """The test's pytest markers, so `-m` picks a tier, a group, a kind of run or a
        role, each with what it picks. An ablation run has a skill run's markers."""
        markers = {tag: f"the eval cases tagged {tag}" for tag in self.case.tags}
        markers[self.case.tier] = f"the {self.case.tier} eval cases"
        markers[self.kind] = f"each eval case's {self.kind} runs"
        if self.kind == ROLE and self.case.role is not None:
            name = self.case.role.role_name
            markers[name] = f"each eval case's role runs of the {name}"
        if self.kind == self.case.default:
            markers[DEFAULT] = "each eval case's default kind of run"
        return markers


def eval_tests(cases: Iterable[EvalCase], *, ablation: bool) -> list[EvalTest]:
    """A test for each run of each eval case, with as many ablation runs as skill runs
    when `ablation` is true."""
    tests = []
    for case in cases:
        if case.skill is not None:
            tests += [
                EvalTest(case, SKILL, number, ablation=kind)
                for kind in ([False, True] if ablation else [False])
                for number in range(1, case.skill.runs + 1)
            ]
        if case.role is not None:
            tests += [
                EvalTest(case, ROLE, number) for number in range(1, case.role.runs + 1)
            ]
    return tests


def picked_runs(picked: Iterable[EvalTest], test: EvalTest, *, ablation: bool) -> int:
    """How many of the tests `picked` are runs of `test`'s eval case and kind of run,
    counting only ablation runs when `ablation` is true, and only the others when it's
    false."""
    return sum(
        (t.case.name, t.kind, t.ablation) == (test.case.name, test.kind, ablation)
        for t in picked
    )


def eval_markers(tests: Iterable[EvalTest]) -> dict[str, str]:
    """Each marker the tests have, with what it picks, for pytest to register."""
    return {name: text for test in tests for name, text in test.markers.items()}
