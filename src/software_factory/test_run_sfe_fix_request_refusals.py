"""Tests of the resumes that `tools/run-sfe.sh --resume` refuses once a run opened its
PR, or when it's given a fix request, with stand-ins for docker and gh on the PATH."""

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory import test_run_sfe_resume
from software_factory.test_run_sfe_fix_request import (
    CHECK_COPY,
    check_stopped,
    copy_made,
    finished_jobs,
    finished_run,
    make_continued,
    refused,
    resume,
    stopped_continuation,
)
from software_factory.test_run_sfe_resume import (
    CONTAINER_ID,
    RUN_BRANCH,
    WORKING_COPY,
    Run,
    admitted_jobs,
    make_run,
)

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe_resume.main_version

# The label of an image that can continue a run.
LABEL = "software-factory.continues-runs"


def test_refuses_to_carry_on_a_job_whose_copy_is_gone(tmp_path: Path) -> None:
    make_continued(tmp_path, stopped_continuation(check_stopped(), (WORKING_COPY,)), 1)

    stderr = refused(tmp_path)

    # TR-381-5: the fix validator would carry on in its copy.
    assert CHECK_COPY.rsplit("/", 1)[1] in stderr
    # FR-381-13: the continuation stopped partway, so its open PR is no reason.
    assert RUN_BRANCH not in stderr


def test_a_new_fix_request_needs_only_the_kept_working_copy(tmp_path: Path) -> None:
    folder = make_continued(tmp_path, stopped_continuation(check_stopped(), ()), 1)

    stderr = refused(tmp_path, fix_request="Fix 2.\n")

    # TR-381-5: the implementer would carry on in the kept working copy. No job of the
    # first fix request is carried on, so the fix validator's copy isn't needed.
    assert WORKING_COPY.rsplit("/", 1)[1] in stderr
    assert CHECK_COPY.rsplit("/", 1)[1] not in stderr

    (folder.parent / f"{folder.name}-copies" / "copies" / "working-copy").mkdir()
    ended = resume(tmp_path, fix_request="Fix 2.\n")

    # TR-381-5.
    assert ended.returncode == 0, ended.stderr
    assert ended.docker_args is not None


@pytest.mark.parametrize("state", ["CLOSED", "MERGED"])
@pytest.mark.parametrize("fix_request", ["Fix it.\n", None])
def test_refuses_a_continuation_whose_pr_is_not_open(
    tmp_path: Path, state: str, fix_request: str | None
) -> None:
    jobs = [*finished_jobs(), *copy_made("fix-request-1")]
    make_continued(tmp_path, stopped_continuation(jobs, (WORKING_COPY,)), 1)

    stderr = refused(tmp_path, fix_request=fix_request, PR_STATE=state)

    # FR-744-7.
    assert RUN_BRANCH in stderr
    assert state.lower() in stderr.lower()


def test_refuses_to_continue_a_run_that_never_opened_a_pr(tmp_path: Path) -> None:
    make_run(tmp_path)

    stderr = refused(tmp_path, fix_request="Fix it.\n", PR_STATE="")

    # FR-744-7.
    assert RUN_BRANCH in stderr
    # TR-744-1.
    assert "jobs.jsonl" in stderr


def test_refuses_to_continue_a_run_with_no_record_of_its_open_pr(
    tmp_path: Path,
) -> None:
    make_run(tmp_path, Run(run_end=None))

    stderr = refused(tmp_path, fix_request="Fix it.\n")

    # TR-744-1: the machine stopped just after the run opened its PR.
    assert "jobs.jsonl" in stderr


def test_refuses_an_image_that_cannot_continue_a_run(tmp_path: Path) -> None:
    make_run(tmp_path, finished_run())

    stderr = refused(tmp_path, fix_request="Fix it.\n", CONTINUES_RUNS="")

    # FR-744-8.
    assert LABEL in stderr


def test_gives_every_reason_it_refuses_a_continuation(tmp_path: Path) -> None:
    run = finished_run(admitted_jobs())
    folder = make_run(tmp_path, replace(run, factory_version="0123456789ab-local"))

    stderr = refused(
        tmp_path,
        fix_request="Fix it.\n",
        PR_STATE="CLOSED",
        CONTINUES_RUNS="",
        RUNNING_RUN_FOLDER=folder.name,
    )

    # FR-381-7: the PR is closed, the job list doesn't record it, the image can't
    # continue a run, an SFE still runs it, and it used a checkout.
    for reason in (
        RUN_BRANCH,
        "jobs.jsonl",
        LABEL,
        CONTAINER_ID,
        "0123456789ab-local",
    ):
        assert reason in stderr


def test_records_no_fix_request_when_a_later_check_refuses(tmp_path: Path) -> None:
    make_run(tmp_path, finished_run())

    stderr = refused(
        tmp_path,
        fix_request="Fix it.\n",
        GIT_CONFIG_GLOBAL="/dev/null",
        GIT_CONFIG_SYSTEM="/dev/null",
    )

    # FR-381-7: the check of the owner's git identity comes after the run's own checks.
    assert "user.name" in stderr


def test_refuses_a_blank_fix_request(tmp_path: Path) -> None:
    make_run(tmp_path, finished_run())

    stderr = refused(tmp_path, fix_request=" \n\t\n")

    # FR-381-7: the reason names the fix request's file.
    assert str(tmp_path / "fix-request.md") in stderr
