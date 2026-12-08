from typing import TYPE_CHECKING

import pytest
import yaml
from pydantic import BaseModel, Field

from software_factory.conftest import commit_file, run_git
from software_factory.repo_init.conftest import (
    INIT_BRANCH,
    file_on,
    init,
    merge_the_pr,
)
from software_factory.repo_init.fake_init_github import REPO_NAME, FakeInitGitHub

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

CHECKS_WORKFLOW = ".github/workflows/checks.yml"
CHECKS_JOB = "make-check"
# GitHub's default status check timeout for a merge queue.
DEFAULT_TIMEOUT_MINUTES = 60

# A project's own checks workflow, changed to fit its setup, that runs the checks job
# on both events.
OWN_WORKFLOW = """\
name: Checks
on: [pull_request, merge_group]
jobs:
  make-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
      - run: make setup
      - run: make check
"""

# Each checks workflow that lacks a part, with the name of the part it lacks.
LACKING_WORKFLOWS = {
    "merge_group": OWN_WORKFLOW.replace("[pull_request, merge_group]", "pull_request"),
    "pull_request": OWN_WORKFLOW.replace("[pull_request, merge_group]", "merge_group"),
    CHECKS_JOB: OWN_WORKFLOW.replace("  make-check:", "  test:"),
}


class Step(BaseModel):
    run: str = ""


class Job(BaseModel):
    steps: list[Step]


class Workflow(BaseModel):
    on: str | list[str] | dict[str, object]
    jobs: dict[str, Job]

    @classmethod
    def read(cls, text: str) -> Workflow:
        data = yaml.safe_load(text)
        # PyYAML reads the key `on` as True.
        data["on"] = data.pop(True)
        return cls.model_validate(data)


class MergeQueue(BaseModel):
    merge_method: str = Field(alias="mergeMethod")
    grouping_strategy: str = Field(alias="groupingStrategy")
    check_response_timeout_minutes: int = Field(alias="checkResponseTimeoutMinutes")


class StatusCheck(BaseModel):
    context: str


class RequiredStatusChecks(BaseModel):
    required_status_checks: list[StatusCheck] = Field(alias="requiredStatusChecks")


class RuleParameters(BaseModel):
    merge_queue: MergeQueue | None = Field(None, alias="mergeQueue")
    required_status_checks: RequiredStatusChecks | None = Field(
        None, alias="requiredStatusChecks"
    )


class Rule(BaseModel):
    type: str
    parameters: RuleParameters


class RefName(BaseModel):
    include: list[str]


class Conditions(BaseModel):
    ref_name: RefName = Field(alias="refName")


class Ruleset(BaseModel):
    """The input of a createRepositoryRuleset mutation, in GitHub's GraphQL shape."""

    target: str
    enforcement: str
    conditions: Conditions
    rules: list[Rule]

    def rule(self, rule_type: str) -> RuleParameters:
        [found] = [x.parameters for x in self.rules if x.type == rule_type]
        return found


def push_checks_workflow(author: Path, text: str) -> None:
    (author / ".github" / "workflows").mkdir(parents=True)
    commit_file(author, CHECKS_WORKFLOW, text)
    run_git("push", "--quiet", "origin", "main", cwd=author)


def assert_requires_the_merge_queue(github: FakeInitGitHub) -> None:
    [ruleset] = [Ruleset.model_validate(x) for x in github.rulesets]
    assert ruleset.target == "BRANCH"
    assert ruleset.enforcement == "ACTIVE"
    assert ruleset.conditions.ref_name.include in (
        ["~DEFAULT_BRANCH"],
        ["refs/heads/main"],
    )
    merge_queue = ruleset.rule("MERGE_QUEUE").merge_queue
    assert merge_queue is not None
    assert merge_queue.merge_method == "MERGE"
    assert merge_queue.grouping_strategy == "ALLGREEN"
    assert merge_queue.check_response_timeout_minutes == DEFAULT_TIMEOUT_MINUTES
    checks = ruleset.rule("REQUIRED_STATUS_CHECKS").required_status_checks
    assert checks is not None
    assert [x.context for x in checks.required_status_checks] == [CHECKS_JOB]


def test_new_repo_gets_a_checks_workflow_for_prs_and_the_merge_queue(
    remote: Path,
) -> None:
    github = FakeInitGitHub()

    check = init(github, remote, check=True)
    result = init(github, remote)

    # FR-590-7.
    text = file_on(remote, INIT_BRANCH, CHECKS_WORKFLOW)
    assert text is not None
    workflow = Workflow.read(text)
    events = {workflow.on} if isinstance(workflow.on, str) else set(workflow.on)
    assert {"pull_request", "merge_group"} <= events
    commands = [step.run.strip() for step in workflow.jobs[CHECKS_JOB].steps]
    assert "make setup" in commands
    assert "make check" in commands
    assert commands.index("make setup") < commands.index("make check")
    assert any(CHECKS_WORKFLOW in line for line in result.lines)
    # FR-57.
    assert any(CHECKS_WORKFLOW in line for line in check.lines)


def test_public_repo_requires_the_merge_queue_once_the_checks_workflow_is_on_main(
    remote: Path, author: Path
) -> None:
    github = FakeInitGitHub()
    init(github, remote)
    # FR-590-8: the checks workflow is only on the init script's PR so far.
    assert github.rulesets == []
    merge_the_pr(github, author)

    check = init(github, remote, check=True)
    # FR-57.
    assert any("merge queue" in line for line in check.lines)
    assert github.rulesets == []

    result = init(github, remote)
    # FR-590-8.
    assert any("merge queue" in line for line in result.lines)
    assert_requires_the_merge_queue(github)

    again = init(github, remote)
    # FR-56.
    assert again.lines == []
    assert len(github.rulesets) == 1


def test_own_checks_workflow_is_kept_and_the_merge_queue_required(
    remote: Path, author: Path
) -> None:
    push_checks_workflow(author, OWN_WORKFLOW)
    github = FakeInitGitHub()

    result = init(github, remote)

    # FR-56.
    assert file_on(remote, INIT_BRANCH, CHECKS_WORKFLOW) == OWN_WORKFLOW
    assert not any(CHECKS_WORKFLOW in line for line in result.lines)
    assert not any(CHECKS_WORKFLOW in warning for warning in result.warnings)
    # FR-590-8.
    assert_requires_the_merge_queue(github)


@pytest.mark.parametrize("lacks", list(LACKING_WORKFLOWS))
def test_checks_workflow_that_lacks_a_part_gets_a_warning(
    remote: Path, author: Path, lacks: str
) -> None:
    text = LACKING_WORKFLOWS[lacks]
    push_checks_workflow(author, text)
    github = FakeInitGitHub()

    check = init(github, remote, check=True)
    result = init(github, remote)

    # FR-590-9.
    for run in (check, result):
        [warning] = [x for x in run.warnings if CHECKS_WORKFLOW in x]
        assert lacks in warning
        assert not any(CHECKS_WORKFLOW in line for line in run.lines)
    # FR-56.
    assert file_on(remote, INIT_BRANCH, CHECKS_WORKFLOW) == text
    # FR-590-8.
    assert github.rulesets == []


def test_auto_merge_is_turned_on_for_a_merge_queue_whatever_the_checks_workflow(
    remote: Path, author: Path
) -> None:
    push_checks_workflow(author, LACKING_WORKFLOWS["merge_group"])
    merge_queue_rule: dict[str, JsonValue] = {
        "type": "MERGE_QUEUE",
        "parameters": {"mergeQueue": {"mergeMethod": "MERGE"}},
    }
    ruleset: dict[str, JsonValue] = {
        "name": "Merge queue",
        "target": "BRANCH",
        "enforcement": "ACTIVE",
        "conditions": {"refName": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [merge_queue_rule],
    }
    github = FakeInitGitHub(rulesets=[ruleset])

    init(github, remote)

    # FR-623-1: the default branch requires the merge queue, though the checks workflow
    # lacks a part and the checks job isn't a required check.
    assert github.auto_merge_allowed is True
    # FR-590-8.
    assert github.rulesets == [ruleset]


def test_private_repo_gets_a_warning_about_the_merge_queue(
    remote: Path, author: Path
) -> None:
    github = FakeInitGitHub(private=True)
    init(github, remote)
    merge_the_pr(github, author)

    check = init(github, remote, check=True)
    result = init(github, remote)

    # FR-590-10.
    for run in (check, result):
        [warning] = [x for x in run.warnings if "merge queue" in x]
        assert REPO_NAME in warning
        assert not any("merge queue" in line for line in run.lines)
    # FR-590-8.
    assert github.rulesets == []
