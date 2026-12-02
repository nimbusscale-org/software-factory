"""The eval's pytest settings: its markers, and the `--ablation` option."""

from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.evals.case import find_cases
from software_factory.evals.eval_tests import ABLATION_OPTION, eval_markers, eval_tests

if TYPE_CHECKING:
    import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        ABLATION_OPTION,
        action="store_true",
        help="Lists a test for an ablation run beside each skill run's test.",
    )


def pytest_configure(config: pytest.Config) -> None:
    cases = find_cases(Path(__file__).parent / "cases")
    # An ablation run's test has the markers of the skill run with its number.
    for name, text in eval_markers(eval_tests(cases, ablation=False)).items():
        config.addinivalue_line("markers", f"{name}: {text}")
