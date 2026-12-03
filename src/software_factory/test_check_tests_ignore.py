import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.test_check_tests import run_python

if TYPE_CHECKING:
    from software_factory.test_check_tests import ScriptResult

CHECK_IGNORE = Path(__file__).parents[2] / "tools" / "check-tests-ignore.py"


def check_ignore(repo: Path, patterns: str) -> ScriptResult:
    """Runs the script from the root of a repo whose settings file sets `patterns`."""
    (repo / "software-factory.toml").write_text(f"[check_tests]\nignore = {patterns}\n")
    return asyncio.run(run_python(CHECK_IGNORE, repo))


@pytest.mark.parametrize("pattern", ["fixtures/", "**/evals/cases/"])
def test_refuses_an_ignore_pattern_outside_the_eval_cases(
    tmp_path: Path, pattern: str
) -> None:
    result = check_ignore(tmp_path, f'["/evals/cases/", "{pattern}"]')

    # CS-13.
    assert result.returncode == 1
    assert pattern in result.stdout + result.stderr


def test_allows_ignore_patterns_inside_the_eval_cases(tmp_path: Path) -> None:
    result = check_ignore(tmp_path, '["/evals/cases/", "evals/cases/**/test_*.py"]')

    # CS-13.
    assert result.returncode == 0
