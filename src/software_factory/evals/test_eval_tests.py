import asyncio
import sys
from pathlib import Path

from software_factory.evals.case import find_cases, load_case
from software_factory.evals.eval_tests import eval_tests
from software_factory.evals.test_case import (
    BOTH,
    PLACE_FILES,
    PROMPT,
    ROLE_GRADER,
    SKILL_GRADER,
    write_case,
)

REPO_ROOT = Path(__file__).parents[3]
EVAL_TESTS = REPO_ROOT / "evals" / "test_evals.py"


def test_each_kind_of_run_gets_a_test_with_its_markers(tmp_path: Path) -> None:
    folder = write_case(
        tmp_path / "one-fact",
        {
            "case.yaml": BOTH,
            "place-files.sh": PLACE_FILES,
            "prompt.md": PROMPT,
            "graders/skill/01-names.md": SKILL_GRADER,
            "graders/role/01-skips.md": ROLE_GRADER,
        },
    )

    tests = eval_tests([load_case(folder)])

    # TD-49: one test for each kind of run, picked with a marker for the eval case's
    # tier, each of its tags, its kind of run, a role run's role, and its default.
    assert {t.test_id: sorted(t.markers) for t in tests} == {
        "one-fact[skill]": ["extended", "items", "review", "skill"],
        "one-fact[role]": [
            "default",
            "extended",
            "items",
            "quality-reviewer",
            "review",
            "role",
        ],
    }


def collected(*args: str) -> list[str]:
    """The IDs of the eval's tests that pytest collects with `args`, failing on a
    marker it doesn't know."""
    stdout = asyncio.run(collect(list(args)))
    return sorted(
        line.split("::test_eval_case[", 1)[1].removesuffix("]")
        for line in stdout.splitlines()
        if "::" in line
    )


async def collect(args: list[str]) -> str:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "pytest",
        "--collect-only",
        "-q",
        "-p",
        "no:cacheprovider",
        "-W",
        "error::pytest.PytestUnknownMarkWarning",
        *args,
        str(EVAL_TESTS),
        cwd=REPO_ROOT,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    stdout, _ = await process.communicate()
    assert process.returncode == 0, stdout.decode()
    return stdout.decode()


def test_markers_pick_the_eval_cases_tests_without_calling_claude() -> None:
    cases = find_cases(REPO_ROOT / "evals" / "cases")

    default = collected("-m", "default", "--ablation")
    roles = collected("-m", "role")
    core = collected("-m", "default and core")
    extended = collected("-m", "default and not regression")

    # TD-49: each eval case's markers are registered, and -m default picks the test
    # of each eval case's default kind of run. --ablation is an option pytest knows.
    assert default == sorted(f"{c.name}[{c.default}]" for c in cases)
    assert roles == sorted(f"{c.name}[role]" for c in cases if c.role is not None)
    # TD-49: a core run's -m picks the core eval cases, and an extended run's picks
    # every eval case not tagged regression.
    assert core == sorted(f"{c.name}[{c.default}]" for c in cases if c.tier == "core")
    assert extended == sorted(
        f"{c.name}[{c.default}]" for c in cases if "regression" not in c.tags
    )
