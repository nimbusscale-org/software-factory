import re
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

REPO = Path(__file__).parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "checks.yml"
MANUAL_SETTINGS = REPO / "board" / "manual-settings.md"
JOBS = ("make-check", "doc-check", "claude-tests")

# Text that tells the merge queue's event apart from a PR's, in a step's `if` or in
# the script of a step whose output that `if` reads.
EVENT_GATE = re.compile(r"merge_group|event_name|EVENT_NAME")
MERGE_QUEUE = re.compile(r"merge.queue|merge_group", re.IGNORECASE)


class Step(BaseModel):
    name: str = ""
    id: str = ""
    uses: str = ""
    run: str = ""
    condition: str | bool = Field("", alias="if")
    inputs: dict[str, str | int | bool] = Field({}, alias="with")


class Job(BaseModel):
    condition: str | bool = Field("", alias="if")
    steps: list[Step]


class Workflow(BaseModel):
    on: str | list[str] | dict[str, object]
    jobs: dict[str, Job]

    def triggers(self) -> set[str]:
        if isinstance(self.on, str):
            return {self.on}
        return set(self.on)


def workflow() -> Workflow:
    data: object = yaml.safe_load(WORKFLOW.read_text())
    assert isinstance(data, dict)
    # PyYAML reads the bare key `on` as True.
    if True in data:
        data["on"] = data.pop(True)
    return Workflow.model_validate(data)


def steps_that_run(job: Job, script: str) -> list[Step]:
    return [step for step in job.steps if script in step.run]


def gate_text(job: Job, step: Step) -> str:
    condition = str(step.condition)
    text = condition
    for step_id in re.findall(r"steps\.([\w-]+)\.", condition):
        for other in job.steps:
            if other.id == step_id:
                text += "\n" + other.run
    return text


def test_each_job_runs_on_pull_request_and_merge_group() -> None:
    data = workflow()

    # FR-590-1: the factory's own repo's merge queue starts its checks with
    # merge_group, and each job reports there.
    assert {"pull_request", "merge_group"} <= data.triggers()
    assert set(JOBS) <= set(data.jobs)
    for name in JOBS:
        assert not EVENT_GATE.search(str(data.jobs[name].condition)), name


def test_make_check_and_doc_check_run_in_full_on_merge_group() -> None:
    data = workflow()

    # FR-590-1: the merge queue tests the PR with the latest main through
    # make-check and doc-check, in full.
    assert "merge_group" in data.triggers()
    for name in ("make-check", "doc-check"):
        for step in data.jobs[name].steps:
            assert not EVENT_GATE.search(str(step.condition)), (name, step.name)
    assert steps_that_run(data.jobs["make-check"], "make check")


def test_doc_check_diffs_against_the_first_parent_on_merge_group() -> None:
    data = workflow()
    job = data.jobs["doc-check"]
    checks = steps_that_run(job, "check_docs.py")
    depths = [
        step.inputs.get("fetch-depth")
        for step in job.steps
        if step.uses.startswith("actions/checkout")
    ]

    # FR-590-1: the merge queue merges with a merge commit, so the first parent of
    # the commit it tests is the branch the PR merges into.
    assert "merge_group" in data.triggers()
    assert len(checks) == 1
    assert re.search(r"check_docs\.py\s+\S+\s+HEAD(\^1?|~1)(\s|$)", checks[0].run)
    assert depths
    assert all(isinstance(depth, int) and depth >= 2 for depth in depths)


def test_claude_tests_skips_the_image_and_its_tests_on_merge_group() -> None:
    job = workflow().jobs["claude-tests"]
    builds = steps_that_run(job, "build-sfe.sh")
    tests = steps_that_run(job, "test-in-sfe.sh")

    # FR-590-1, FR-162, CS-540-1: in the merge queue, claude-tests passes without
    # building the SFE's image or running the tests that call Claude and the
    # container tests.
    assert builds
    assert tests
    for step in builds + tests:
        assert EVENT_GATE.search(gate_text(job, step)), step.name


def comments(lines: list[str]) -> str:
    return "\n".join(line for line in lines if line.strip().startswith("#"))


def test_the_workflow_says_why_it_runs_in_the_merge_queue() -> None:
    lines = WORKFLOW.read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "claude-tests:")

    # FR-590-1: a comment says why the workflow runs on merge_group, and one in the
    # claude-tests job says why it doesn't run its tests there.
    assert MERGE_QUEUE.search(comments(lines[:start]))
    assert MERGE_QUEUE.search(comments(lines[start:]))


def merge_queue_section() -> str:
    sections = re.split(r"(?m)^(?=## )", MANUAL_SETTINGS.read_text())
    found = [
        part for part in sections if re.match(r"## .*merge queue", part, re.IGNORECASE)
    ]
    assert found, "board/manual-settings.md has no ## section on the merge queue"
    return found[0]


def test_manual_settings_give_the_merge_queue_settings() -> None:
    section = merge_queue_section()

    # FR-590-1: the how-to doc gives the merge queue's settings for main on the
    # factory's own repo: a merge commit, the CI's jobs as its required checks, and
    # a 30-minute status check timeout.
    assert re.search(r"merge commit", section, re.IGNORECASE)
    for name in JOBS:
        assert name in section, name
    assert "30 minutes" in section
