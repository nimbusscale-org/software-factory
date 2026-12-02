import asyncio
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.evals.case import ROLE, SKILL, find_cases, load_case
from software_factory.evals.eval_tests import eval_tests, picked_runs
from software_factory.evals.test_case import (
    BOTH,
    PLACE_FILES,
    PROMPT,
    ROLE_GRADER,
    SKILL_GRADER,
    write_case,
)

if TYPE_CHECKING:
    from software_factory.evals.case import EvalCase, RunKind

REPO_ROOT = Path(__file__).parents[3]
EVAL_TESTS = REPO_ROOT / "evals" / "test_evals.py"


def test_each_run_gets_a_test_with_its_kind_of_runs_markers(tmp_path: Path) -> None:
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

    tests = eval_tests([load_case(folder)], ablation=True)

    skill = ["extended", "items", "review", "skill"]
    role = ["default", "extended", "items", "quality-reviewer", "review", "role"]
    # TD-49: one test for each run, 3 of each kind here, picked with a marker for the
    # eval case's tier, each of its tags, its kind of run, a role run's role, and its
    # default. An ablation run is picked as a skill run is.
    assert {t.test_id: sorted(t.markers) for t in tests} == {
        "one-fact[skill-1]": skill,
        "one-fact[skill-2]": skill,
        "one-fact[skill-3]": skill,
        "one-fact[skill-ablation-1]": skill,
        "one-fact[skill-ablation-2]": skill,
        "one-fact[skill-ablation-3]": skill,
        "one-fact[role-1]": role,
        "one-fact[role-2]": role,
        "one-fact[role-3]": role,
    }


def test_ablation_runs_are_listed_only_when_asked_for(tmp_path: Path) -> None:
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

    tests = eval_tests([load_case(folder)], ablation=False)

    # TD-49: the eval lists ablation runs as tests only when --ablation asks for them,
    # since they double the cost of the skill runs.
    assert not any(t.ablation for t in tests)
    assert len(tests) == 6


def test_counts_only_the_runs_picked(tmp_path: Path) -> None:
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
    tests = eval_tests([load_case(folder)], ablation=True)
    by_id = {t.test_id: t for t in tests}
    # As -k "skill-2 or skill-ablation" picks them.
    picked = [
        by_id["one-fact[skill-2]"],
        by_id["one-fact[skill-ablation-1]"],
        by_id["one-fact[skill-ablation-3]"],
    ]
    test = by_id["one-fact[skill-2]"]

    counts = (
        picked_runs(picked, test, ablation=False),
        picked_runs(picked, test, ablation=True),
        picked_runs(picked, by_id["one-fact[role-1]"], ablation=False),
    )

    # Bug: when -k picked only some of an eval case's runs, the summary counted the
    # runs it left out as runs that didn't pass.
    assert counts == (1, 2, 0)


def collected(*args: str) -> list[str]:
    """The IDs of the eval's tests that pytest collects with `args`, failing on a
    marker it doesn't know."""
    stdout = asyncio.run(collect(list(args)))
    return sorted(
        line.split("::test_eval_run[", 1)[1].removesuffix("]")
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


def runs(case: EvalCase, kind: RunKind, *, ablation: bool = False) -> list[str]:
    """The test IDs of the eval case's runs of the kind `kind`, from its case.yaml."""
    settings = case.skill if kind == SKILL else case.role
    if settings is None:
        return []
    labels = [kind, f"{kind}-ablation"] if ablation and kind == SKILL else [kind]
    return [
        f"{case.name}[{label}-{number}]"
        for label in labels
        for number in range(1, settings.runs + 1)
    ]


def test_markers_pick_each_run_of_the_eval_cases_without_calling_claude() -> None:
    cases = find_cases(REPO_ROOT / "evals" / "cases")
    tagged = [c for c in cases if "terms" in c.tags]
    doc_reviewed = [c for c in cases if c.role and c.role.role_name == "doc-reviewer"]
    [one] = [c for c in cases if c.name == "quality-review-later-round"]

    default = collected("-m", "default", "--ablation")
    roles = collected("-m", "role")
    terms = collected("-m", "terms")
    doc_reviewer = collected("-m", "doc-reviewer")
    by_name = collected("-m", "skill or role", "-k", one.name)
    core = collected("-m", "default and core")
    extended = collected("-m", "default and not regression")

    # TD-49: each eval case's markers are registered, and -m default picks each run
    # of each eval case's default kind of run, ablation runs included with
    # --ablation, which is an option pytest knows.
    assert default == sorted(
        test for c in cases for test in runs(c, c.default, ablation=True)
    )
    # TD-49: -m with a kind of run, a tag or a role, and -k with an eval case's name,
    # pick each run of the eval cases they pick.
    assert roles == sorted(test for c in cases for test in runs(c, ROLE))
    assert terms == sorted(
        test for c in tagged for kind in (SKILL, ROLE) for test in runs(c, kind)
    )
    assert doc_reviewer == sorted(test for c in doc_reviewed for test in runs(c, ROLE))
    assert by_name == runs(one, ROLE)
    # TR-48: a core run's -m picks each run of the core eval cases, and an extended
    # run's picks each run of every eval case not tagged regression.
    assert core == sorted(
        test for c in cases if c.tier == "core" for test in runs(c, c.default)
    )
    assert extended == sorted(
        test for c in cases if "regression" not in c.tags for test in runs(c, c.default)
    )
