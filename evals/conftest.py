"""The eval's pytest settings: its markers, the `--ablation` option, and what pytest skips."""

from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.evals.case import find_cases
from software_factory.evals.eval_tests import ABLATION_OPTION, eval_markers, eval_tests

if TYPE_CHECKING:
    import pytest

# The eval cases' files are the repos the cases build. Their tests import those repos' code, so
# they can't run from here.
collect_ignore_glob = ["cases/*"]


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        ABLATION_OPTION,
        action="store_true",
        help="Lists as many ablation runs as skill runs for each eval case too.",
    )


def pytest_configure(config: pytest.Config) -> None:
    cases = find_cases(Path(__file__).parent / "cases")
    ablation = bool(config.getoption(ABLATION_OPTION))
    for name, text in eval_markers(eval_tests(cases, ablation=ablation)).items():
        config.addinivalue_line("markers", f"{name}: {text}")
