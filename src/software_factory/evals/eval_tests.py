"""The eval's pytest tests, one for each eval case and each kind of run it has, and the
pytest markers that pick them."""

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
    case: EvalCase
    kind: RunKind

    @property
    def test_id(self) -> str:
        return f"{self.case.name}[{self.kind}]"

    @property
    def markers(self) -> dict[str, str]:
        """The test's pytest markers, so `-m` picks a tier, a group, a kind of run or a
        role, each with what it picks."""
        markers = {tag: f"the eval cases tagged {tag}" for tag in self.case.tags}
        markers[self.case.tier] = f"the {self.case.tier} eval cases"
        markers[self.kind] = f"each eval case's {self.kind} runs"
        if self.kind == ROLE and self.case.role is not None:
            name = self.case.role.role_name
            markers[name] = f"each eval case's role runs of the {name}"
        if self.kind == self.case.default:
            markers[DEFAULT] = "each eval case's default kind of run"
        return markers


def eval_tests(cases: Iterable[EvalCase]) -> list[EvalTest]:
    tests = []
    for case in cases:
        if case.skill is not None:
            tests.append(EvalTest(case, SKILL))
        if case.role is not None:
            tests.append(EvalTest(case, ROLE))
    return tests


def eval_markers(tests: Iterable[EvalTest]) -> dict[str, str]:
    """Each marker the tests have, with what it picks, for pytest to register."""
    return {name: text for test in tests for name, text in test.markers.items()}
