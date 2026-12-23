"""Tests of how `tools/run-sfe.sh --resume` finds a run and starts its SFE, with
stand-ins for docker and gh on the PATH."""

import asyncio
import itertools
import json
import os
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from software_factory import test_run_sfe
from software_factory.git.command import REPO_ENV_VARS

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe.main_version

REPO = "example-org/example-repo"
RUN_IMAGE_ID = "sha256:" + "a1" * 32
LATEST_IMAGE_ID = "sha256:" + "b2" * 32
RUN_FOLDER_LABEL = "software-factory.run-folder"
RUN_MOUNT = "/home/sfe/run"
COPIES_MOUNT = "/home/sfe/copies"
WORKING_COPY = f"{COPIES_MOUNT}/working-copy"
REVIEW_COPY = f"{COPIES_MOUNT}/review-1-quality-reviewer"
RUN_BRANCH = "factory/issue-1-20261203-100000"
RUN_NAME = "20261203T100000Z-example-org-example-repo-1"
CONTAINER_ID = "c0ffee5e1ec7"

ENDED_WITHOUT_PR: dict[str, object] = {
    "outcome": "ended_without_pr",
    "reason": "The implementer's session ended with an error.",
    "pull_request": None,
    "github_changes": [],
    "usage_limit": None,
    "usage_limit_resets_at": None,
}

# `docker image inspect` fails for the image GONE_IMAGE names. With a format that reads
# .Id, it prints the image ID it was given, or LATEST_IMAGE_ID for an image's name.
# With another format it prints the start script's entrypoint or the version in
# IMAGE_VERSION_FILE.
# `docker ps` prints CONTAINER_ID when its arguments name RUNNING_RUN_FOLDER.
# `docker run` writes its arguments to DOCKER_ARGS, one a line, the modes of the copies
# folder and its holder to COPIES_MODES, and whether the run folder held run-end.json to
# RUN_END_AT_START. When USAGE_LIMIT is set, it records in run-end.json that the run
# ended on that limit, which resets RESETS_IN seconds from now. It writes the time it
# ended to DOCKER_ENDED, and exits with DOCKER_EXIT, else 0.
FAKE_DOCKER = """#!/usr/bin/env bash
case "$1" in
  image)
    if [[ -n "${GONE_IMAGE:-}" && " $* " == *" $GONE_IMAGE "* ]]; then exit 1; fi
    if [[ "$*" == *.Id* ]]; then
      for arg in "$@"; do
        if [[ "$arg" == sha256:* ]]; then echo "$arg"; exit 0; fi
      done
      echo "$LATEST_IMAGE_ID"
    elif [[ "$*" == *Entrypoint* ]]; then echo '["bash","/factory/tools/start-sfe.sh"]'
    else cat "$IMAGE_VERSION_FILE"; fi
    ;;
  ps)
    if [[ -n "${RUNNING_RUN_FOLDER:-}" && "$*" == *"$RUNNING_RUN_FOLDER"* ]]; then
      echo "$CONTAINER_ID"
    fi
    ;;
  run)
    shift
    printf '%s\\n' "$@" > "$DOCKER_ARGS"
    previous=""
    for arg in "$@"; do
      if [[ "$previous" == --volume ]]; then
        case "$arg" in
          *":$RUN_MOUNT") run_volume="${arg%:*}" ;;
          *":$COPIES_MOUNT") copies_volume="${arg%:*}" ;;
        esac
      fi
      previous="$arg"
    done
    if [[ -n "${copies_volume:-}" ]]; then
      stat -c '%a' "$copies_volume" "$(dirname "$copies_volume")" > "$COPIES_MODES"
    fi
    if [[ -e "$run_volume/run-end.json" ]]; then echo yes; else echo no; fi \\
      > "$RUN_END_AT_START"
    if [[ -n "${USAGE_LIMIT:-}" ]]; then
      resets_at="$(date -u -d "@$(($(date +%s) + RESETS_IN))" '+%Y-%m-%dT%H:%M:%SZ')"
      printf '{"outcome": "ended_without_pr", "reason": "The usage limit.",
        "pull_request": null, "github_changes": [], "usage_limit": "%s",
        "usage_limit_resets_at": "%s"}\\n' "$USAGE_LIMIT" "$resets_at" \\
        > "$run_volume/run-end.json"
    fi
    date +%s.%N > "$DOCKER_ENDED"
    exit "${DOCKER_EXIT:-0}"
    ;;
esac
"""

# `gh pr list` prints a PR when it's asked for every PR whose head is PR_BRANCH, and no
# PR otherwise.
FAKE_GH = """#!/usr/bin/env bash
case "$1 $2" in
  "auth token") echo token-for-github ;;
  "pr list")
    if [[ -n "${PR_BRANCH:-}" && " $* " == *" --head $PR_BRANCH "* \\
      && " $* " == *" --state all "* ]]; then
      echo '[{"number": 7}]'
    else
      echo '[]'
    fi
    ;;
  *) exit 1 ;;
esac
"""


@dataclass
class Ended:
    """How a call of the script ended."""

    returncode: int
    stderr: str
    # The arguments it gave `docker run`, or None when it didn't run Docker.
    docker_args: list[str] | None
    # The seconds from Docker's end to the script's, or None when Docker didn't run.
    after_docker: float | None


def runs_folder(tmp_path: Path) -> Path:
    return tmp_path / "data" / "software-factory" / "runs"


def admitted_jobs() -> list[dict[str, object]]:
    """The job list of a run that stopped as its implementer worked."""
    return [
        {"line": "run_branch", "run_branch": RUN_BRANCH},
        {
            "line": "finish",
            "kind": "admission",
            "count": 1,
            "handed_back": {"working_copy": WORKING_COPY},
        },
        {
            "line": "start",
            "kind": "implementer",
            "count": 1,
            "session_id": "8d0f3a52-0c3e-4b8e-9a51-3f7d2c1b0a99",
            "copy": WORKING_COPY,
        },
    ]


@dataclass(frozen=True)
class Run:
    """A run that stopped, as its run folder records it. Each field is one that a test
    changes."""

    name: str = RUN_NAME
    started_at: str = "2026-12-03T10:00:00Z"
    arguments: tuple[str, ...] = (REPO, "1")
    entrypoint: str | None = None
    factory_version: str = "0123456789ab"
    # None leaves image_id out of run.json.
    image_id: str | None = RUN_IMAGE_ID
    # The job list's lines, or None for admitted_jobs(). An empty list leaves no list.
    jobs: list[dict[str, object]] | None = None
    # None leaves no run-end.json, as when the run's machine stopped.
    run_end: dict[str, object] | None = field(
        default_factory=lambda: dict(ENDED_WITHOUT_PR)
    )
    # The copies in the holder, as paths in the SFE, or None for no holder.
    copies: tuple[str, ...] | None = (WORKING_COPY,)


def make_run(tmp_path: Path, run_record: Run | None = None) -> Path:
    """Makes the run folder of a run that stopped, and its copies' holder when it has
    one, with a file in each copy. Hands back the run folder."""
    record = run_record or Run()
    name = record.name
    folder = runs_folder(tmp_path) / name
    (folder / "transcripts").mkdir(parents=True)
    folder.chmod(0o700)
    run: dict[str, object] = {
        "started_at": record.started_at,
        "factory_version": record.factory_version,
        "image": "software-factory-sfe:latest",
        "entrypoint": record.entrypoint,
        "arguments": list(record.arguments),
    }
    if record.image_id is not None:
        run["image_id"] = record.image_id
    (folder / "run.json").write_text(json.dumps(run, indent=2))
    lines = admitted_jobs() if record.jobs is None else record.jobs
    if lines:
        text = "".join(json.dumps(line) + "\n" for line in lines)
        (folder / "jobs.jsonl").write_text(text)
    if record.run_end is not None:
        (folder / "run-end.json").write_text(json.dumps(record.run_end, indent=2))
    if record.copies is not None:
        holder = folder.parent / f"{name}-copies"
        (holder / "copies").mkdir(parents=True)
        holder.chmod(0o700)
        (holder / "copies").chmod(0o711)
        for copy in record.copies:
            path = holder / "copies" / copy.removeprefix(f"{COPIES_MOUNT}/")
            path.mkdir()
            (path / "notes.txt").write_text("Not committed yet.\n")
    return folder


def run_sfe(tmp_path: Path, *args: str, **settings: str) -> Ended:
    """Runs run-sfe.sh in the clone of the factory's repo, with `settings` in the stand-
    ins' environment, and hands back how it ended."""
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir(exist_ok=True)
    for name, script in {"docker": FAKE_DOCKER, "gh": FAKE_GH}.items():
        (bin_folder / name).write_text(script)
        (bin_folder / name).chmod(0o755)
    env_file = tmp_path / ".env"
    env_file.write_text("FACTORY_CLAUDE_CODE_OAUTH_TOKEN=token\n")
    records = tmp_path / "records"
    shutil.rmtree(records, ignore_errors=True)
    records.mkdir()
    environment = {
        **{
            name: value
            for name, value in os.environ.items()
            if name not in REPO_ENV_VARS and name != "FACTORY_RESET_MARGIN_SECONDS"
        },
        "PATH": f"{bin_folder}:{os.environ['PATH']}",
        "FACTORY_ENV_FILE": str(env_file),
        "XDG_DATA_HOME": str(tmp_path / "data"),
        "IMAGE_VERSION_FILE": str(tmp_path / "image-version"),
        "LATEST_IMAGE_ID": LATEST_IMAGE_ID,
        "CONTAINER_ID": CONTAINER_ID,
        "RUN_MOUNT": RUN_MOUNT,
        "COPIES_MOUNT": COPIES_MOUNT,
        "DOCKER_ARGS": str(records / "docker-args"),
        "COPIES_MODES": str(records / "copies-modes"),
        "RUN_END_AT_START": str(records / "run-end-at-start"),
        "DOCKER_ENDED": str(records / "docker-ended"),
        **settings,
    }
    bash = shutil.which("bash")
    assert bash is not None
    run_sfe_script = tmp_path / "factory-repo" / "tools" / "run-sfe.sh"
    returncode, stderr = asyncio.run(
        run_script(bash, [str(run_sfe_script), *args], environment, tmp_path)
    )
    ended = time.time()
    docker_args = records / "docker-args"
    docker_ended = records / "docker-ended"
    return Ended(
        returncode=returncode,
        stderr=stderr,
        docker_args=(
            docker_args.read_text().splitlines() if docker_args.exists() else None
        ),
        after_docker=(
            ended - float(docker_ended.read_text()) if docker_ended.exists() else None
        ),
    )


async def run_script(
    bash: str, args: list[str], environment: dict[str, str], cwd: Path
) -> tuple[int, str]:
    process = await asyncio.create_subprocess_exec(
        bash,
        *args,
        env=environment,
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=120)
    except TimeoutError:
        process.kill()
        raise
    assert process.returncode is not None
    return process.returncode, stderr.decode()


def volume(docker_args: list[str], mount: str) -> Path:
    """The folder on the machine that `docker run` mounts at `mount`."""
    [source] = [
        Path(arg.removesuffix(f":{mount}"))
        for previous, arg in itertools.pairwise(docker_args)
        if previous == "--volume" and arg.endswith(f":{mount}")
    ]
    return source


def test_resumes_the_issues_newest_run(tmp_path: Path) -> None:
    older = make_run(
        tmp_path,
        Run(
            name="20261201T100000Z-example-org-example-repo-1",
            started_at="2026-12-01T10:00:00Z",
            image_id="sha256:" + "c3" * 32,
        ),
    )
    newest = make_run(tmp_path)
    # Started later, but each is a run of something else. The first has the same
    # folder name as a run of the issue would.
    for other in (
        Run(
            name="20261204T100000Z-example-org-example-repo-1",
            started_at="2026-12-04T10:00:00Z",
            arguments=("example/org-example-repo", "1"),
        ),
        Run(
            name="20261205T100000Z-review-example-org-example-repo-1",
            started_at="2026-12-05T10:00:00Z",
            entrypoint="/opt/sfe/venv/bin/review",
        ),
        Run(
            name="20261206T100000Z-example-org-example-repo-12",
            started_at="2026-12-06T10:00:00Z",
            arguments=(REPO, "12"),
        ),
    ):
        make_run(tmp_path, other)
    before = sorted(path.name for path in runs_folder(tmp_path).iterdir())

    ended = run_sfe(tmp_path, "--resume", REPO, "1")

    assert ended.returncode == 0, ended.stderr
    assert ended.docker_args is not None
    # FR-381-1: the SFE gets the newest run's own folders, and the command carries it
    # on.
    assert volume(ended.docker_args, RUN_MOUNT) == newest
    assert f"FACTORY_RUN_FOLDER={newest.name}" in ended.docker_args
    copies = volume(ended.docker_args, COPIES_MOUNT)
    assert copies == newest.parent / f"{newest.name}-copies" / "copies"
    image_at = ended.docker_args.index(RUN_IMAGE_ID)
    assert sorted(ended.docker_args[image_at + 1 :]) == sorted([REPO, "1", "--resume"])
    # FR-381-1: a resume carries on the same run, so it makes no run folder.
    after = sorted(path.name for path in runs_folder(tmp_path).iterdir())
    assert after == before
    assert (copies / "working-copy" / "notes.txt").exists()
    assert not (older / "resumes.jsonl").exists()
    # FR-381-8, TD-381-5: the SFE is made from the image the run recorded, not the
    # image the name gives now.
    assert LATEST_IMAGE_ID not in ended.docker_args
    # FR-381-5: the SFE's container names the run folder it runs, so a later resume
    # can tell it's still going.
    assert any(
        arg.endswith(f"{RUN_FOLDER_LABEL}={newest.name}") for arg in ended.docker_args
    )
