"""Tests of .github/workflows/publish-image.yml, which publishes the SFE's image."""

import re

import yaml
from pydantic import BaseModel, Field

from software_factory.test_ci_merge_queue import REPO, Job, steps_that_run

WORKFLOW = REPO / ".github" / "workflows" / "publish-image.yml"
BUILD_SCRIPT = "tools/build-sfe.sh"

# Text that names the commit that started the workflow, in place of main's newest one.
STARTING_COMMIT = re.compile(
    r"github\.sha|GITHUB_SHA|github\.event\.(after|head_commit)"
)


class Concurrency(BaseModel):
    group: str
    # GitHub's default is false.
    cancel_in_progress: bool | str = Field(default=False, alias="cancel-in-progress")


class PublishWorkflow(BaseModel):
    concurrency: Concurrency
    jobs: dict[str, Job]


def workflow() -> PublishWorkflow:
    return PublishWorkflow.model_validate(yaml.safe_load(WORKFLOW.read_text()))


def test_builds_mains_newest_commit() -> None:
    jobs = [
        job for job in workflow().jobs.values() if steps_that_run(job, BUILD_SCRIPT)
    ]
    assert len(jobs) == 1
    [job] = jobs
    first_build = job.steps.index(steps_that_run(job, BUILD_SCRIPT)[0])
    checkouts = [
        (at, step.inputs.get("ref"))
        for at, step in enumerate(job.steps)
        if step.uses.startswith("actions/checkout@")
    ]

    # TR-689-2: the build takes main's newest commit when it starts, so running an old
    # workflow run again can't publish an older image.
    assert checkouts
    assert checkouts[0][0] < first_build
    assert {ref for _, ref in checkouts} <= {"main", "refs/heads/main"}
    for step in job.steps:
        code = [
            line for line in step.run.splitlines() if not line.lstrip().startswith("#")
        ]
        inputs = [str(value) for value in step.inputs.values()]
        assert not STARTING_COMMIT.search("\n".join(code + inputs)), step.name


def test_one_build_goes_at_a_time_and_ends_on_its_own() -> None:
    concurrency = workflow().concurrency

    # TR-689-2: every run of the workflow is in one group, so a build of an older commit
    # can't end after a build of a newer one. A group with an expression in it, such as
    # the commit, could differ between runs.
    assert concurrency.group
    assert "${{" not in concurrency.group
    # TR-689-2: a build that's going isn't cancelled partway through publishing.
    assert concurrency.cancel_in_progress is False
