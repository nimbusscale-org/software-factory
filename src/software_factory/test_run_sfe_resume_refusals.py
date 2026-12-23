"""Tests of the resumes that `tools/run-sfe.sh --resume` refuses, with stand-ins for
docker and gh on the PATH."""

from typing import TYPE_CHECKING

import pytest

from software_factory import test_run_sfe_resume
from software_factory.test_run_sfe_resume import (
    CONTAINER_ID,
    ENDED_WITHOUT_PR,
    REPO,
    REVIEW_COPY,
    RUN_BRANCH,
    RUN_FOLDER_LABEL,
    RUN_IMAGE_ID,
    RUN_MOUNT,
    WORKING_COPY,
    Ended,
    Run,
    admitted_jobs,
    make_run,
    run_sfe,
    runs_folder,
    volume,
)

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe_resume.main_version

# The start of the quality reviewer's job, in the copy for its review.
REVIEWER_START = {
    "line": "start",
    "kind": "quality_reviewer",
    "count": 1,
    "session_id": "5e2b9c71-4a8d-4f3e-b6c0-1d2e3f4a5b6c",
    "copy": REVIEW_COPY,
}


def snapshot(tmp_path: Path) -> dict[str, tuple[int, bytes | None]]:
    """Each path under the runs folder, with its mode and, for a file, what it holds."""
    folder = runs_folder(tmp_path)
    return {
        str(path.relative_to(folder)): (
            path.stat().st_mode,
            path.read_bytes() if path.is_file() else None,
        )
        for path in [folder, *folder.rglob("*")]
    }


def resume_refused(tmp_path: Path, **settings: str) -> Ended:
    """Asks for a resume of the issue, and checks it was refused with no change made.
    Hands back how the script ended."""
    before = snapshot(tmp_path)

    ended = run_sfe(tmp_path, "--resume", REPO, "1", **settings)

    # FR-381-7: a refusal starts no SFE, and changes nothing in the run's folders.
    assert ended.returncode != 0
    assert ended.docker_args is None
    assert snapshot(tmp_path) == before
    return ended


def test_refuses_an_issue_with_no_run_on_the_machine(tmp_path: Path) -> None:
    make_run(
        tmp_path,
        Run(
            name="20261203T100000Z-example-org-example-repo-12", arguments=(REPO, "12")
        ),
    )
    make_run(
        tmp_path,
        Run(
            name="20261204T100000Z-review-example-org-example-repo-1",
            entrypoint="/opt/sfe/venv/bin/review",
        ),
    )

    ended = resume_refused(tmp_path)

    # FR-381-4.
    assert "no run" in ended.stderr.lower()


def test_refuses_a_run_whose_recorded_end_says_it_opened_its_pr(
    tmp_path: Path,
) -> None:
    opened_pr = {
        **ENDED_WITHOUT_PR,
        "outcome": "opened_pr",
        "reason": None,
        "pull_request": "https://github.com/example-org/example-repo/pull/7",
    }
    make_run(tmp_path, Run(run_end=opened_pr))

    ended = resume_refused(tmp_path)

    # FR-381-13.
    assert RUN_BRANCH in ended.stderr


def test_refuses_a_run_whose_branch_has_a_pr_on_github(tmp_path: Path) -> None:
    make_run(tmp_path, Run(run_end=None))

    ended = resume_refused(tmp_path, PR_BRANCH=RUN_BRANCH)

    # FR-381-13: the run opened its PR, though its machine stopped before it recorded
    # its end.
    assert RUN_BRANCH in ended.stderr


def test_refuses_a_run_an_sfe_still_runs(tmp_path: Path) -> None:
    folder = make_run(tmp_path, Run(run_end=None))

    ended = resume_refused(tmp_path, RUNNING_RUN_FOLDER=folder.name)

    # FR-381-5.
    assert CONTAINER_ID in ended.stderr


def test_refuses_a_run_that_used_a_checkout_of_the_factorys_repo(
    tmp_path: Path,
) -> None:
    make_run(tmp_path, Run(factory_version="0123456789ab-local"))

    ended = resume_refused(tmp_path)

    # FR-381-6.
    assert "0123456789ab-local" in ended.stderr


def test_refuses_a_run_whose_image_is_gone(tmp_path: Path) -> None:
    make_run(tmp_path)

    ended = resume_refused(tmp_path, GONE_IMAGE=RUN_IMAGE_ID)

    # FR-381-14.
    assert RUN_IMAGE_ID in ended.stderr


def test_refuses_a_run_that_recorded_no_image(tmp_path: Path) -> None:
    make_run(tmp_path, Run(image_id=None))

    ended = resume_refused(tmp_path)

    # FR-381-14: a run started before its image's ID was recorded can't be resumed
    # from its own image.
    assert "image id" in ended.stderr.lower()


def test_refuses_a_run_whose_working_copy_is_gone(tmp_path: Path) -> None:
    make_run(tmp_path, Run(copies=()))

    ended = resume_refused(tmp_path)

    # TR-381-5: the admission phase finished, so the working copy is carried on.
    assert WORKING_COPY.rsplit("/", 1)[1] in ended.stderr


def test_refuses_a_run_whose_unfinished_jobs_copy_is_gone(tmp_path: Path) -> None:
    make_run(tmp_path, Run(jobs=[*admitted_jobs(), REVIEWER_START]))

    ended = resume_refused(tmp_path)

    # TR-381-5: the quality reviewer's job has no finish, so it carries on in its
    # copy.
    assert REVIEW_COPY.rsplit("/", 1)[1] in ended.stderr


def test_refuses_a_run_whose_unfinished_fix_request_jobs_copy_is_gone(
    tmp_path: Path,
) -> None:
    issues_finish = {
        "line": "finish",
        "kind": "quality_reviewer",
        "count": 1,
        "fix_request": None,
        "handed_back": {"findings": []},
    }
    start = {**REVIEWER_START, "fix_request": "fix-request-1"}
    make_run(tmp_path, Run(jobs=[*admitted_jobs(), issues_finish, start]))

    ended = resume_refused(tmp_path)

    # TR-381-5: the finish is of the issue's own first job of the kind, so the fix
    # request's first job of the kind still carries on in its copy.
    assert REVIEW_COPY.rsplit("/", 1)[1] in ended.stderr


def test_resumes_a_run_whose_finished_jobs_copy_is_gone(tmp_path: Path) -> None:
    reviewer_finish = {
        "line": "finish",
        "kind": "quality_reviewer",
        "count": 1,
        "handed_back": {"findings": []},
    }
    make_run(tmp_path, Run(jobs=[*admitted_jobs(), REVIEWER_START, reviewer_finish]))

    ended = run_sfe(tmp_path, "--resume", REPO, "1")

    # TR-381-5: no agent carries on in the copy of a job that finished, so the resume
    # doesn't need it.
    assert ended.returncode == 0, ended.stderr
    assert ended.docker_args is not None
    assert RUN_IMAGE_ID in ended.docker_args


def test_refuses_a_run_with_no_job_list(tmp_path: Path) -> None:
    make_run(tmp_path, Run(jobs=[]))

    ended = resume_refused(tmp_path)

    # TR-525-3.
    assert "jobs.jsonl" in ended.stderr


def test_gives_every_reason_it_refuses(tmp_path: Path) -> None:
    folder = make_run(
        tmp_path,
        Run(
            factory_version="0123456789ab-local",
            jobs=[*admitted_jobs(), REVIEWER_START],
        ),
    )

    ended = resume_refused(
        tmp_path,
        PR_BRANCH=RUN_BRANCH,
        RUNNING_RUN_FOLDER=folder.name,
        GONE_IMAGE=RUN_IMAGE_ID,
    )

    # FR-381-7: the run opened its PR, an SFE still runs it, it used a checkout, its
    # image is gone, and a copy it carries on is gone.
    for reason in (
        RUN_BRANCH,
        CONTAINER_ID,
        "0123456789ab-local",
        RUN_IMAGE_ID,
        REVIEW_COPY.rsplit("/", 1)[1],
    ):
        assert reason in ended.stderr


def test_gives_every_reason_for_a_run_with_no_job_list(tmp_path: Path) -> None:
    make_run(tmp_path, Run(factory_version="0123456789ab-local", jobs=[]))

    ended = resume_refused(tmp_path)

    # FR-381-7.
    assert "jobs.jsonl" in ended.stderr
    assert "0123456789ab-local" in ended.stderr


@pytest.mark.parametrize("option", ["--factory", "--image"])
def test_refuses_to_resume_with_other_factory_code(tmp_path: Path, option: str) -> None:
    make_run(tmp_path)
    choice = {
        "--factory": str(tmp_path / "factory-repo"),
        "--image": "software-factory-sfe:0123456789ab",
    }[option]
    before = snapshot(tmp_path)

    ended = run_sfe(tmp_path, option, choice, "--resume", REPO, "1")

    # FR-381-8, TD-381-5: a resume uses the image the run recorded, so it refuses to be
    # given other factory code.
    assert ended.returncode != 0
    assert ended.docker_args is None
    assert option in ended.stderr
    assert snapshot(tmp_path) == before


def test_every_sfe_names_its_run_folder(tmp_path: Path) -> None:
    run = run_sfe(tmp_path, REPO, "1")
    review = run_sfe(tmp_path, "--review", REPO, "5")

    # FR-381-5: each SFE's container names its run folder, for a run or a command.
    for ended in (run, review):
        assert ended.returncode == 0, ended.stderr
        assert ended.docker_args is not None
        name = volume(ended.docker_args, RUN_MOUNT).name
        assert any(
            arg.endswith(f"{RUN_FOLDER_LABEL}={name}") for arg in ended.docker_args
        )
