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
        help="Each skill test does as many ablation runs as skill runs too.",
    )


def pytest_configure(config: pytest.Config) -> None:
    cases = find_cases(Path(__file__).parent / "cases")
    for name, text in eval_markers(eval_tests(cases)).items():
        config.addinivalue_line("markers", f"{name}: {text}")
