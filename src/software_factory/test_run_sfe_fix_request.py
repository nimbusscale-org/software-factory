"""Tests of `tools/run-sfe.sh --resume` on a run that opened its PR, with a fix request
and without one, with stand-ins for docker and gh on the PATH."""

import json
import os
import re
import time
from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory import test_run_sfe_resume
from software_factory.test_run_sfe_resume import (
    COPIES_MOUNT,
    ENDED_WITHOUT_PR,
    LATEST_IMAGE_ID,
    REPO,
    RUN_BRANCH,
    RUN_IMAGE_ID,
    RUN_MOUNT,
    WORKING_COPY,
    Ended,
    Run,
    admitted_jobs,
    make_run,
    run_sfe,
    volume,
)
from software_factory.test_run_sfe_resume_refusals import snapshot

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe_resume.main_version

type JobLine = dict[str, object]

PR_URL = "https://github.com/example-org/example-repo/pull/7"
CHECK_COPY = f"{COPIES_MOUNT}/fix-request-1-check-1"
OPENED_PR = {
    **ENDED_WITHOUT_PR,
    "outcome": "opened_pr",
    "reason": None,
    "pull_request": PR_URL,
}
UPDATED_PR = {**OPENED_PR, "outcome": "updated_pr"}
ENDED_BEFORE_PR_UPDATE = {
    **OPENED_PR,
    "outcome": "ended_before_pr_update",
    "reason": "The implementer's session ended with an error.",
}
# A form feed is a line break to some readers of lines.
FIX_REQUEST = (
    "# The total is wrong\n\n"
    'A "cart" with 2 items at $5 shows `5`\\n.\fFix it, it\'s 10.\n\n'
)

# Prints the label CONTINUES_RUNS gives the run's image, and no label for another image.
# `docker run` copies the fix requests the run folder holds then to REQUESTS_AT_START.
# The rest goes to the stand-in that test_run_sfe_resume.py makes.
FAKE_DOCKER = """#!/usr/bin/env bash
if [[ "$1" == image && "$*" == *continues-runs* ]]; then
  if [[ " $* " == *" $RUN_IMAGE_ID "* ]]; then echo "$CONTINUES_RUNS"; else echo; fi
  exit 0
fi
if [[ "$1" == run ]]; then
  for arg in "$@"; do
    if [[ "$arg" == *":$RUN_MOUNT" ]]; then
      cp "${arg%:*}/fix-requests.jsonl" "$REQUESTS_AT_START" 2>/dev/null || true
    fi
  done
fi
exec "$OTHER_DOCKER" "$@"
"""

# `gh pr list` prints the run branch's one PR, in the state PR_STATE, or no PR when
# that's empty.
FAKE_GH = """#!/usr/bin/env bash
case "$1 $2" in
  "auth token") echo token-for-github ;;
  "pr list")
    if [[ -n "$PR_STATE" && " $* " == *" --head $RUN_BRANCH "* \\
      && " $* " == *" --state all "* ]]; then
      echo '[{"number": 7, "state": "'"$PR_STATE"'"}]'
    else
      echo '[]'
    fi
    ;;
  *) exit 1 ;;
esac
"""


def start(
    kind: str, fix_request: str | None, copy: str, session_id: str | None
) -> JobLine:
    return {
        "line": "start",
        "kind": kind,
        "count": 1,
        "fix_request": fix_request,
        "session_id": session_id,
        "copy": copy,
    }


def finish(kind: str, fix_request: str | None, **handed_back: object) -> JobLine:
    return {
        "line": "finish",
        "kind": kind,
        "count": 1,
        "fix_request": fix_request,
        "handed_back": handed_back,
    }


def finished_jobs() -> list[JobLine]:
    """The job list of a run that opened its PR."""
    return [
        *admitted_jobs(),
        finish("implementer", None),
        finish("pull_request", None),
    ]


def copy_made(fix_request: str) -> list[JobLine]:
    return [
        start("working_copy", fix_request, WORKING_COPY, None),
        finish("working_copy", fix_request, commit="a" * 40),
    ]


def check_stopped() -> list[JobLine]:
    """The job list of a continuation that stopped as its fix validator worked."""
    return [
        *finished_jobs(),
        *copy_made("fix-request-1"),
        start("fix_validator", "fix-request-1", CHECK_COPY, "a-session"),
    ]


def finished_run(jobs: list[JobLine] | None = None) -> Run:
    """A run that opened its PR and removed its copies."""
    return Run(jobs=jobs or finished_jobs(), run_end=OPENED_PR, copies=None)


def stopped_continuation(
    jobs: list[JobLine], copies: tuple[str, ...] | None = None
) -> Run:
    return Run(jobs=jobs, run_end=ENDED_BEFORE_PR_UPDATE, copies=copies)


def make_continued(tmp_path: Path, run: Run, fix_requests: int) -> Path:
    """Makes the run folder of `run`, with `fix_requests` fix requests recorded."""
    folder = make_run(tmp_path, run)
    lines = [
        json.dumps({"text": f"Fix {n}.\n", "asked_at": "2026-12-04T09:00:00Z"}) + "\n"
        for n in range(1, fix_requests + 1)
    ]
    (folder / "fix-requests.jsonl").write_text("".join(lines))
    return folder


def resume(tmp_path: Path, *, fix_request: str | None = None, **settings: str) -> Ended:
    """Asks for a resume of the issue, with a fix request of the text `fix_request` when
    it's given. The run's PR is open, and its image can continue a run, unless
    `settings` says otherwise."""
    front = tmp_path / "front-bin"
    front.mkdir(exist_ok=True)
    for name, script in {"docker": FAKE_DOCKER, "gh": FAKE_GH}.items():
        (front / name).write_text(script)
        (front / name).chmod(0o755)
    options = []
    if fix_request is not None:
        path = tmp_path / "fix-request.md"
        path.write_text(fix_request)
        options = ["--fix-request", str(path)]
    stand_ins = {
        "PATH": f"{front}:{os.environ['PATH']}",
        "OTHER_DOCKER": str(tmp_path / "bin" / "docker"),
        "REQUESTS_AT_START": str(tmp_path / "requests-at-start"),
        "RUN_IMAGE_ID": RUN_IMAGE_ID,
        "RUN_BRANCH": RUN_BRANCH,
        "PR_STATE": "OPEN",
        "CONTINUES_RUNS": "true",
    }
    return run_sfe(
        tmp_path, "--resume", *options, REPO, "1", **{**stand_ins, **settings}
    )


def refused(tmp_path: Path, *, fix_request: str | None = None, **settings: str) -> str:
    """Asks for a resume, and checks it was refused with no change made. Hands back what
    the script printed on stderr."""
    before = snapshot(tmp_path)

    ended = resume(tmp_path, fix_request=fix_request, **settings)

    # FR-381-7: a refusal starts no SFE, and changes nothing in the run's folders.
    assert ended.returncode != 0
    assert ended.docker_args is None
    assert snapshot(tmp_path) == before
    return ended.stderr


def test_continues_a_finished_run_with_a_fix_request(tmp_path: Path) -> None:
    folder = make_run(tmp_path, finished_run())
    asked = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    ended = resume(tmp_path, fix_request=FIX_REQUEST)

    # TR-381-5: the run removed its copies when it opened its PR (TR-524-1), so a
    # continuation needs none.
    assert ended.returncode == 0, ended.stderr
    assert ended.docker_args is not None
    # TD-744-1: the workflow gets the same command as for any resume, and the resume is
    # recorded in the same way.
    assert volume(ended.docker_args, RUN_MOUNT) == folder
    image_at = ended.docker_args.index(RUN_IMAGE_ID)
    assert sorted(ended.docker_args[image_at + 1 :]) == sorted([REPO, "1", "--resume"])
    [resumed] = (folder / "resumes.jsonl").read_text().splitlines()
    assert json.loads(resumed)["previous_end"] == OPENED_PR
    # FR-381-8.
    assert LATEST_IMAGE_ID not in ended.docker_args
    # TD-744-1: the run has the whole fix request once its SFE starts.
    [line] = (tmp_path / "requests-at-start").read_bytes().splitlines()
    recorded = json.loads(line)
    assert recorded.keys() == {"text", "asked_at"}
    assert recorded["text"] == FIX_REQUEST
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", recorded["asked_at"])
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    assert asked <= recorded["asked_at"] <= now


def test_adds_a_fix_request_after_one_that_is_done(tmp_path: Path) -> None:
    jobs = [
        *finished_jobs(),
        *copy_made("fix-request-1"),
        finish("pull_request", "fix-request-1"),
    ]
    updated = replace(finished_run(jobs), run_end=UPDATED_PR)
    folder = make_continued(tmp_path, updated, 1)
    first = (folder / "fix-requests.jsonl").read_text()

    ended = resume(tmp_path, fix_request="Fix 2.\n")

    # TR-381-5: the first continuation removed its copy once its change was on the PR
    # (TR-524-1), so the second needs none.
    assert ended.returncode == 0, ended.stderr
    # TD-744-1: a fix request's place in the file is its ID, so the first stays first.
    kept = (folder / "fix-requests.jsonl").read_text()
    assert kept.startswith(first)
    [added] = kept.removeprefix(first).splitlines()
    assert json.loads(added)["text"] == "Fix 2.\n"


def test_only_the_newest_fix_request_says_whether_there_is_work_left(
    tmp_path: Path,
) -> None:
    made = [*finished_jobs(), *copy_made("fix-request-2")]
    done = finished_run([*made, finish("pull_request", "fix-request-2")])
    folder = make_continued(tmp_path, replace(done, run_end=UPDATED_PR), 2)

    stderr = refused(tmp_path)

    # FR-381-13: the second fix request took in the first, which has no finish of its
    # own, and is done.
    assert RUN_BRANCH in stderr

    text = "".join(json.dumps(line) + "\n" for line in made)
    (folder / "jobs.jsonl").write_text(text)
    (folder / "run-end.json").write_text(json.dumps(ENDED_BEFORE_PR_UPDATE))
    (folder.parent / f"{folder.name}-copies" / "copies" / "working-copy").mkdir(
        parents=True
    )
    ended = resume(tmp_path)

    # FR-381-13: the newest continuation stopped partway, so the resume isn't refused.
    assert ended.returncode == 0, ended.stderr
    assert ended.docker_args is not None


def test_resumes_a_continuation_that_stopped_as_it_made_its_copy(
    tmp_path: Path,
) -> None:
    jobs = [
        *check_stopped(),
        start("working_copy", "fix-request-2", WORKING_COPY, None),
    ]
    folder = make_continued(tmp_path, stopped_continuation(jobs), 2)
    requests = (folder / "fix-requests.jsonl").read_text()

    ended = resume(tmp_path)

    # TR-381-5: no agent worked in the half-made copy, and the resume carries on no job
    # of the first fix request, so neither copy is needed.
    assert ended.returncode == 0, ended.stderr
    assert ended.docker_args is not None
    # TD-744-1: a resume with no fix request adds none.
    assert (folder / "fix-requests.jsonl").read_text() == requests
