"""The checks workflow the init script adds to a project's repo, and what it needs to
hold for the default branch to require the merge queue."""

from typing import TYPE_CHECKING

import yaml

if TYPE_CHECKING:
    from pathlib import Path

CHECKS_WORKFLOW_FILE = ".github/workflows/checks.yml"
# GitHub names a GitHub Actions job's check by the job's key, when the job sets no
# name, so this is the required check's name too.
CHECKS_JOB = "make-check"
CHECKS_EVENTS = ("pull_request", "merge_group")

# Meets FR-590-7.
CHECKS_WORKFLOW = f"""\
# Runs the project's checks on each PR and in the merge queue. The factory's init
# script adds this file when the repo has none. Change it to fit the project's setup,
# such as a tool that make setup needs. Keep the {CHECKS_JOB} job's name and both
# events. The default branch requires the {CHECKS_JOB} check, and the merge queue
# starts its checks with the merge_group event. The merge queue removes a PR whose
# required check never reports.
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
    """The name of each part the checks workflow lacks: the checks job, or an event it
    doesn't run on. Every part, when the text isn't a workflow."""
    try:
        workflow: object = yaml.safe_load(text)
    except yaml.YAMLError:
        workflow = None
    if not isinstance(workflow, dict):
        return [CHECKS_JOB, *CHECKS_EVENTS]
    gaps: list[str] = []
    jobs: object = workflow.get("jobs")
    if not isinstance(jobs, dict) or CHECKS_JOB not in jobs:
        gaps.append(CHECKS_JOB)
    # PyYAML reads the key `on` as True, as YAML 1.1 reads the word on.
    on: object = workflow.get(True, workflow.get("on"))
    events: set[object]
    if isinstance(on, str):
        events = {on}
    elif isinstance(on, list | dict):
        events = set(on)
    else:
        events = set()
    gaps.extend(event for event in CHECKS_EVENTS if event not in events)
    return gaps


def checks_workflow_warnings(repo: Path) -> list[str]:
    """Meets FR-590-9, for a checks workflow the checkout at `repo` already has."""
    path = repo / CHECKS_WORKFLOW_FILE
    if not path.exists():
        return []
    gaps = checks_workflow_gaps(path.read_text(encoding="utf-8", errors="replace"))
    if not gaps:
        return []
    parts = [
        f"a {gap} job" if gap == CHECKS_JOB else f"the {gap} event" for gap in gaps
    ]
    warning = (
        f"{CHECKS_WORKFLOW_FILE} lacks {' and '.join(parts)}. Until the default"
        " branch's copy has it, the init script leaves the default branch's rules as"
        " they are, since a PR whose required check never reports can't merge."
    )
    return [warning]
