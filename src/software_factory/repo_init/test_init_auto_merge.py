from typing import TYPE_CHECKING

from software_factory.conftest import commit_file, run_git
from software_factory.repo_init.conftest import init
from software_factory.repo_init.fake_init_github import FakeInitGitHub

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.repo_init.command import InitResult

CHECKS_WORKFLOW = ".github/workflows/checks.yml"
CHECKS_JOB = "make-check"

# A checks workflow that runs the checks job on each PR and in the merge queue.
READY_WORKFLOW = """\
name: Checks
on: [pull_request, merge_group]
jobs:
  make-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: make setup
      - run: make check
"""

# The same workflow, but it doesn't run in the merge queue.
NOT_READY_WORKFLOW = READY_WORKFLOW.replace(
    "[pull_request, merge_group]", "pull_request"
)

# A ruleset someone else added, in GitHub's GraphQL input shape, that has the default
# branch require the merge queue and the checks job.
EXISTING_RULESET: dict[str, JsonValue] = {
    "name": "Merge queue",
    "target": "BRANCH",
    "enforcement": "ACTIVE",
    "conditions": {"refName": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
    "rules": [
        {
            "type": "MERGE_QUEUE",
            "parameters": {
                "mergeQueue": {"mergeMethod": "MERGE", "groupingStrategy": "ALLGREEN"}
            },
        },
        {
            "type": "REQUIRED_STATUS_CHECKS",
            "parameters": {
                "requiredStatusChecks": {
                    "requiredStatusChecks": [{"context": CHECKS_JOB}],
                    "strictRequiredStatusChecksPolicy": False,
                }
            },
        },
    ],
}


def push_checks_workflow(author: Path, text: str) -> None:
    (author / ".github" / "workflows").mkdir(parents=True)
    commit_file(author, CHECKS_WORKFLOW, text)
    run_git("push", "--quiet", "origin", "main", cwd=author)


def auto_merge_lines(result: InitResult) -> list[str]:
    return [line for line in result.lines if "auto-merge" in line.lower()]


def test_auto_merge_is_turned_on_when_the_init_script_adds_the_merge_queue(
    remote: Path, author: Path
) -> None:
    push_checks_workflow(author, READY_WORKFLOW)
    github = FakeInitGitHub(auto_merge_allowed=False)

    check = init(github, remote, check=True)
    # FR-57: the check lists the change and makes none.
    assert auto_merge_lines(check)
    assert github.auto_merge_allowed is False

    result = init(github, remote)
    # FR-623-1.
    assert auto_merge_lines(result)
    assert github.auto_merge_allowed is True

    again = init(github, remote)
    # FR-56.
    assert auto_merge_lines(again) == []
    assert github.auto_merge_allowed is True


def test_auto_merge_is_turned_on_when_the_branch_already_requires_the_merge_queue(
    remote: Path, author: Path
) -> None:
    push_checks_workflow(author, READY_WORKFLOW)
    github = FakeInitGitHub(auto_merge_allowed=False, rulesets=[EXISTING_RULESET])

    check = init(github, remote, check=True)
    # FR-57.
    assert auto_merge_lines(check)
    assert github.auto_merge_allowed is False

    result = init(github, remote)
    # FR-623-1.
    assert auto_merge_lines(result)
    assert github.auto_merge_allowed is True
    # FR-56: the merge queue the branch already requires is left as it is.
    assert github.rulesets == [EXISTING_RULESET]


def test_auto_merge_already_on_is_left_as_it_is(remote: Path, author: Path) -> None:
    push_checks_workflow(author, READY_WORKFLOW)
    github = FakeInitGitHub(auto_merge_allowed=True, rulesets=[EXISTING_RULESET])

    check = init(github, remote, check=True)
    result = init(github, remote)

    # FR-56.
    assert auto_merge_lines(check) == []
    assert auto_merge_lines(result) == []
    assert github.auto_merge_allowed is True


def test_auto_merge_stays_off_when_the_merge_queue_isnt_required(
    remote: Path, author: Path
) -> None:
    push_checks_workflow(author, NOT_READY_WORKFLOW)
    github = FakeInitGitHub(auto_merge_allowed=False)

    result = init(github, remote)

    # FR-623-1: the init script doesn't have this branch require the merge queue
    # (FR-590-9), so it leaves auto-merge off.
    assert github.rulesets == []
    assert auto_merge_lines(result) == []
    assert github.auto_merge_allowed is False


def test_auto_merge_stays_off_on_a_private_repo(remote: Path, author: Path) -> None:
    push_checks_workflow(author, READY_WORKFLOW)
    github = FakeInitGitHub(private=True, auto_merge_allowed=False)

    result = init(github, remote)

    # FR-623-1 holds only for a public repo.
    assert auto_merge_lines(result) == []
    assert github.auto_merge_allowed is False
