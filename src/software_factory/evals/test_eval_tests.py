import asyncio
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.evals.case import ROLE, SKILL, find_cases, load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.eval_run import EvalServices
from software_factory.evals.eval_tests import EvalTest, eval_tests, run_eval_test
from software_factory.evals.summary import RoleCaseRecord, SkillCaseRecord
from software_factory.evals.test_case import (
    BOTH,
    PLACE_FILES,
    PROMPT,
    ROLE_GRADER,
    SKILL_GRADER,
    SKILL_ONLY,
    write_case,
)
from software_factory.evals.test_eval_run import FakeJudges, skips_case
from software_factory.evals.test_skill_run import (
    FakeSessions,
    write_limits_case,
    writes_the_spec,
)
from software_factory.evals.test_summary import START, read_summary
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.fake_agent_sdk import FakeQuery

if TYPE_CHECKING:
    from software_factory.evals.case import EvalCase, RunKind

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

    tests = eval_tests([load_case(folder)], ablation=True)

    skill = ["items", "review", "skill"]
    role = ["default", "items", "quality-reviewer", "review", "role"]
    # TD-49: one test for each run, picked with a marker for each of the eval case's
    # tags, its kind of run, a role run's role, and the eval case's default.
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


def test_ablation_runs_get_tests_only_when_asked_for(tmp_path: Path) -> None:
    folder = write_case(
        tmp_path / "limits",
        {
            "case.yaml": SKILL_ONLY,
            "place-files.sh": PLACE_FILES,
            "prompt.md": PROMPT,
            "graders/skill/01-names.md": SKILL_GRADER,
        },
    )

    tests = eval_tests([load_case(folder)], ablation=False)

    # TR-45: ablation runs get tests only when --ablation is given.
    assert [t.test_id for t in tests] == ["limits[skill-1]"]


def test_ablation_runs_test_passes_when_a_grader_doesnt_hold(tmp_path: Path) -> None:
    case = load_case(write_limits_case(tmp_path))
    services = EvalServices(
        role_query=FakeSessions([]),
        judge_query=FakeJudges({"limit": ["fail"] * 6}),
        session_query=FakeSessions([writes_the_spec(), writes_the_spec()]),
        transcripts=tmp_path / "transcripts",
        role_users=FAKE_ROLE_USERS,
    )
    folder = tmp_path / "run"
    folder.mkdir()

    def run(test: EvalTest) -> str | None:
        return asyncio.run(run_eval_test(test, services, folder, START))

    ablation_failure = run(EvalTest(case, SKILL, 1, ablation=True))
    skill_failure = run(EvalTest(case, SKILL, 1))

    [record] = read_summary(folder).eval_cases
    assert isinstance(record, SkillCaseRecord)
    # TR-42: the skill run's test fails, since a grader doesn't hold.
    assert (record.runs, record.passed_runs) == (1, 0)
    assert skill_failure is not None
    assert "summary.json" in skill_failure
    # TR-45: the ablation run failed a grader too.
    assert (record.ablation_runs, record.passed_ablation_runs) == (1, 0)
    # TR-42: an ablation run's test passes whatever its graders say.
    assert ablation_failure is None


def test_run_whose_test_raises_counts_as_not_passed(tmp_path: Path) -> None:
    case = skips_case(tmp_path)
    case.place_files.write_text("echo 'no repo here'\nexit 1\n")
    services = EvalServices(
        role_query=FakeQuery([]),
        judge_query=FakeJudges({}),
        session_query=FakeQuery([]),
        transcripts=tmp_path / "transcripts",
        role_users=FAKE_ROLE_USERS,
    )
    folder = tmp_path / "run"
    folder.mkdir()

    with pytest.raises(EvalCaseError, match="no repo here"):
        asyncio.run(run_eval_test(EvalTest(case, ROLE, 1), services, folder, START))

    [record] = read_summary(folder).eval_cases
    assert isinstance(record, RoleCaseRecord)
    [role_run] = record.role_runs
    # Bug: a run whose test raised before it kept its run was left out of its eval
    # case's record, so the record could read as a full pass.
    assert (record.runs, record.passed_runs) == (1, 0)
    assert role_run.role_error is not None
    assert "EvalCaseError" in role_run.role_error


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


def run_ids(case: EvalCase, kind: RunKind, *, ablation: bool = False) -> list[str]:
    """The IDs of the tests of each of the eval case's runs of the kind `kind`, with
    its ablation runs when `ablation` is true and `kind` is skill."""
    runs = case.skill if kind == "skill" else case.role
    if runs is None:
        return []
    numbers = range(1, runs.runs + 1)
    ids = [f"{case.name}[{kind}-{n}]" for n in numbers]
    if ablation and kind == "skill":
        ids += [f"{case.name}[skill-ablation-{n}]" for n in numbers]
    return ids


def every_run_id(case: EvalCase) -> list[str]:
    return run_ids(case, "skill") + run_ids(case, "role")


def test_markers_pick_the_eval_cases_tests_without_calling_claude() -> None:
    cases = find_cases(REPO_ROOT / "evals" / "cases")
    tagged = [c for c in cases if "items" in c.tags]
    doc_reviewer = [c for c in cases if c.role and c.role.role_name == "doc-reviewer"]
    [one] = [c for c in cases if c.name == "review-roles-review-clean"]

    default = collected("-m", "default", "--ablation")
    roles = collected("-m", "role")
    items = collected("-m", "items")
    doc_reviews = collected("-m", "doc-reviewer")
    # Each with a -m, since without one the repo's pytest settings leave out every
    # test marked claude.
    one_default = collected("-m", "default and not regression", "-k", one.name)
    one_case = collected("-m", "skill or role", "-k", one.name)

    # TD-49: each eval case's markers are registered, and a marker, or -k with an
    # eval case's name, picks a test for each run of each eval case it picks, of the
    # kinds of run it picks. --ablation is an option pytest knows.
    assert default == sorted(
        i for c in cases for i in run_ids(c, c.default, ablation=True)
    )
    assert roles == sorted(i for c in cases for i in run_ids(c, "role"))
    assert items == sorted(i for c in tagged for i in every_run_id(c))
    assert doc_reviews == sorted(i for c in doc_reviewer for i in run_ids(c, "role"))
    assert one_default == sorted(run_ids(one, one.default))
    assert one_case == sorted(every_run_id(one))
