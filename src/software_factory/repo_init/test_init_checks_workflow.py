from typing import TYPE_CHECKING

from software_factory.conftest import commit_file, run_git
from software_factory.repo_init.checks_workflow import (
    CHECKS_JOB,
    CHECKS_WORKFLOW,
    CHECKS_WORKFLOW_FILE,
)
from software_factory.repo_init.conftest import init
from software_factory.repo_init.fake_init_github import FakeInitGitHub

if TYPE_CHECKING:
    from pathlib import Path

LACKS_MERGE_GROUP = CHECKS_WORKFLOW.replace("  merge_group:\n", "")
NAMED_JOB = CHECKS_WORKFLOW.replace(
    "    runs-on: ubuntu-latest\n", "    name: Run checks\n    runs-on: ubuntu-latest\n"
)


def push_checks_workflow(author: Path, text: str) -> None:
    (author / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
    commit_file(author, CHECKS_WORKFLOW_FILE, text)
    run_git("push", "--quiet", "origin", "main", cwd=author)


def workflow_warnings(warnings: list[str]) -> list[str]:
    return [x for x in warnings if CHECKS_WORKFLOW_FILE in x]


def test_a_fix_on_main_while_the_init_pr_is_open_clears_the_warning(
    remote: Path, author: Path
) -> None:
    push_checks_workflow(author, LACKS_MERGE_GROUP)
    github = FakeInitGitHub()
    first = init(github, remote)
    push_checks_workflow(author, CHECKS_WORKFLOW)

    again = init(github, remote)

    # FR-590-9.
    assert len(workflow_warnings(first.warnings)) == 1
    assert workflow_warnings(again.warnings) == []
    # FR-590-8.
    assert len(github.rulesets) == 1


def test_a_lacking_workflow_on_main_is_warned_about_while_the_init_pr_is_open(
    remote: Path, author: Path
) -> None:
    github = FakeInitGitHub()
    init(github, remote)
    push_checks_workflow(author, LACKS_MERGE_GROUP)

    again = init(github, remote)

    # FR-590-9.
    [warning] = workflow_warnings(again.warnings)
    assert "merge_group" in warning
    # FR-590-8.
    assert github.rulesets == []


def test_a_checks_job_with_a_name_of_its_own_is_warned_about(
    remote: Path, author: Path
) -> None:
    push_checks_workflow(author, NAMED_JOB)
    github = FakeInitGitHub()

    result = init(github, remote)

    # FR-590-9: a job's name of its own is its check's name, so make-check never
    # reports.
    [warning] = workflow_warnings(result.warnings)
    assert CHECKS_JOB in warning
    # FR-590-8.
    assert github.rulesets == []
