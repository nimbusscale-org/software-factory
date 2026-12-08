"""The checks workflow the init script adds to a project's repo, and what it needs to
hold for the default branch to require the merge queue."""

import yaml

CHECKS_WORKFLOW_FILE = ".github/workflows/checks.yml"
# GitHub names a GitHub Actions job's check by the job's key, when the job sets no
# name and has no matrix, so this is the required check's name too.
CHECKS_JOB = "make-check"
CHECKS_EVENTS = ("pull_request", "merge_group")

# Meets FR-590-7.
CHECKS_WORKFLOW = f"""\
# Runs the project's checks on each PR and in the merge queue. The factory's init
# script adds this file when the repo has none. Change it to fit the project's setup,
# such as a tool that make setup needs. Keep the {CHECKS_JOB} job's key, give the job
# no name of its own and no matrix, and keep both events. GitHub names the job's check
# by its key when the job has no name and no matrix, and the default branch can
# require the {CHECKS_JOB} check. The merge queue starts its checks with the
# merge_group event, and it removes a PR whose required check never reports.
name: Checks

on:
  pull_request:
  merge_group:

permissions:
  contents: read

jobs:
  {CHECKS_JOB}:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - run: make setup
      - run: make check
"""


def checks_workflow_gaps(text: str) -> list[str]:
    """Each part the checks workflow lacks, in words for the owner that name it: the
    checks job, a check named for it, or an event it doesn't run on. Every part, when
    the text isn't a workflow."""
    job_gap = f"a {CHECKS_JOB} job"
    event_gaps = [f"the {event} event" for event in CHECKS_EVENTS]
    try:
        workflow: object = yaml.safe_load(text)
    except yaml.YAMLError:
        workflow = None
    if not isinstance(workflow, dict):
        return [job_gap, *event_gaps]
    gaps: list[str] = []
    jobs: object = workflow.get("jobs")
    job: object = jobs.get(CHECKS_JOB) if isinstance(jobs, dict) else None
    strategy: object = job.get("strategy") if isinstance(job, dict) else None
    if not isinstance(job, dict):
        gaps.append(job_gap)
    elif job.get("name", CHECKS_JOB) != CHECKS_JOB or (
        isinstance(strategy, dict) and "matrix" in strategy
    ):
        gaps.append(
            f"a {CHECKS_JOB} job whose check GitHub names {CHECKS_JOB}, with no"
            " name of its own and no matrix"
        )
    # PyYAML reads the key `on` as True, as YAML 1.1 reads the word on.
    on: object = workflow.get(True, workflow.get("on"))
    events: set[str]
    if isinstance(on, str):
        events = {on}
    elif isinstance(on, list | dict):
        events = {event for event in on if isinstance(event, str)}
    else:
        events = set()
    gaps.extend(
        gap
        for event, gap in zip(CHECKS_EVENTS, event_gaps, strict=True)
        if event not in events
    )
    return gaps


def checks_workflow_warnings(text: str | None) -> list[str]:
    """Meets FR-590-9, for the checks workflow's `text`, or None when there's none."""
    if text is None:
        return []
    gaps = checks_workflow_gaps(text)
    if not gaps:
        return []
    warning = (
        f"{CHECKS_WORKFLOW_FILE} lacks {' and '.join(gaps)}. Until the default"
        " branch's copy has it, the init script leaves the default branch's rules as"
        " they are, since a PR whose required check never reports can't merge."
    )
    return [warning]
