"""Tests of a resumed run whose admission phase never finished, and of the command's
option that resumes a run."""

import asyncio
import json
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.github.api import Repo
from software_factory.github.fake_github import REPO
from software_factory.loop.command import parse_request
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    RUN_BRANCH,
    STARTED,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    quality_reviewer_turn,
    services,
)
from software_factory.loop.copies import working_copy_path
from software_factory.loop.run import RunRequest, run
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

JOB_LIST = "jobs.jsonl"
RESUMED = STARTED + timedelta(days=1)


def test_command_takes_resume_before_the_repo_and_issue() -> None:
    request = parse_request(["--resume", "example-org/example-repo", "7"])

    # FR-381-1: `tools/run-sfe.sh --resume` runs the command with `--resume` first.
    assert request.resume is True
    assert request.repo == Repo(owner="example-org", name="example-repo")
    assert request.issue_number == 7


def test_resumed_run_runs_its_admission_phase_again_in_a_new_clone(
    remote: Path, tmp_path: Path
) -> None:
    # A run whose machine stopped as it cloned the working copy: its job list names
    # only its run branch, and it left a half-made copy at the working copy's path.
    (tmp_path / JOB_LIST).write_text(
        json.dumps({"line": "run_branch", "run_branch": RUN_BRANCH}) + "\n"
    )
    half_made = working_copy_path(tmp_path / "copies", REPO)
    half_made.mkdir(parents=True)
    (half_made / "HALF-MADE.md").write_text("Left by the stop\n")
    github = fake_github()
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    resumed_services = replace(
        services(github, roles, remote, tmp_path / "copies"),
        job_list=tmp_path / JOB_LIST,
    )
    request = RunRequest(
        repo=REPO, issue_number=ISSUE_NUMBER, started_at=RESUMED, resume=True
    )

    asyncio.run(run(request, resumed_services))

    # FR-381-2: the admission phase didn't finish, so it runs again from its start.
    assert len(roles.options_of(IMPLEMENTER.name)) == 1
    files = run_git("ls-tree", "-r", "--name-only", RUN_BRANCH, cwd=remote)
    assert "HALF-MADE.md" not in files.splitlines()
    [opened] = github.pull_requests
    # FR-381-3.
    assert opened.head == RUN_BRANCH
