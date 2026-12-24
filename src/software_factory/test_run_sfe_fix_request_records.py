"""Tests of how `tools/run-sfe.sh --resume` reads a finished run's job list and the fix
request's file, with stand-ins for docker and gh on the PATH."""

import json
from typing import TYPE_CHECKING

from software_factory import test_run_sfe_resume
from software_factory.test_run_sfe_fix_request import (
    finish,
    finished_jobs,
    finished_run,
    make_continued,
    refused,
    resume,
)
from software_factory.test_run_sfe_resume import (
    REPO,
    RUN_BRANCH,
    admitted_jobs,
    make_run,
    run_sfe,
)

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe_resume.main_version


def test_gives_a_missing_fix_request_with_the_other_reasons(tmp_path: Path) -> None:
    make_run(tmp_path, finished_run(admitted_jobs()))
    missing = str(tmp_path / "missing.md")

    ended = run_sfe(tmp_path, "--resume", "--fix-request", missing, REPO, "1")

    assert ended.returncode != 0
    assert ended.docker_args is None
    # FR-381-7: the file is missing, and the job list has no record of the run's PR.
    assert missing in ended.stderr
    assert "jobs.jsonl" in ended.stderr


def test_goes_by_the_pr_the_run_opened(tmp_path: Path) -> None:
    opened = finish("pull_request", None, pull_request={"number": 6})
    make_run(tmp_path, finished_run([*finished_jobs()[:-1], opened]))

    stderr = refused(tmp_path, fix_request="Fix it.\n")

    # FR-744-7: the open PR from the run branch, number 7, isn't the one the run opened.
    assert RUN_BRANCH in stderr


def test_reads_a_job_list_with_a_line_separator_in_a_result(tmp_path: Path) -> None:
    folder = make_run(tmp_path, finished_run())
    result = finish("check_step", None, output="one\u2028two")
    with (folder / "jobs.jsonl").open("a", encoding="utf-8") as jobs:
        jobs.write(json.dumps(result, ensure_ascii=False) + "\n")

    ended = resume(tmp_path, fix_request="Fix it.\n")

    # Bug: a line separator in what a job handed back split its line in two, and the
    # resume was refused for a line that isn't JSON.
    assert ended.returncode == 0, ended.stderr


def test_counts_a_last_line_with_no_line_end_as_not_written(tmp_path: Path) -> None:
    folder = make_run(tmp_path, finished_run())
    jobs = folder / "jobs.jsonl"
    jobs.write_bytes(jobs.read_bytes().removesuffix(b"\n"))

    stderr = refused(tmp_path, fix_request="Fix it.\n")

    # TR-744-1: the stop cut off the record that the run opened its PR.
    assert "jobs.jsonl" in stderr


def test_refuses_when_the_job_list_names_no_run_branch(tmp_path: Path) -> None:
    make_run(tmp_path, finished_run(finished_jobs()[1:]))

    stderr = refused(tmp_path, fix_request="Fix it.\n")

    # FR-744-7: with no run branch, nothing can show that the PR is open.
    assert "run branch" in stderr


def test_keeps_fix_requests_apart_after_a_missing_line_end(tmp_path: Path) -> None:
    folder = make_continued(tmp_path, finished_run(), 1)
    requests = folder / "fix-requests.jsonl"
    requests.write_bytes(requests.read_bytes().removesuffix(b"\n"))

    ended = resume(tmp_path, fix_request="Fix 2.\n")

    assert ended.returncode == 0, ended.stderr
    # Bug: a fix request joined the last line of a file with no line end.
    texts = [json.loads(line)["text"] for line in requests.read_text().splitlines()]
    assert texts == ["Fix 1.\n", "Fix 2.\n"]
