"""Tests of evals/run-evals.sh and evals/accept-eval-run.sh, with stand-ins for
docker and gh on the PATH."""

import asyncio
import json
import os
import shutil
import signal
from pathlib import Path

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.git.command import REPO_ENV_VARS

REPO_ROOT = Path(__file__).parents[3]
EVALS = REPO_ROOT / "evals"
IMAGE_ID = "sha256:0123456789abcdef"

# `docker image inspect` hands back IMAGE_ID as the image's ID, and the start script as
# its entrypoint.
# `docker run` first makes the file DOCKER_RUN_SLEEPS names and sleeps, when that's set,
# until SIGINT ends it, as the docker CLI passes it on to the container.
# It writes its arguments, and the values of the variables the eval run gets, to the
# file DOCKER_RUN names, one a line. Then it writes a summary and a transcript
# into the folder it mounts at /home/sfe/run, as an eval run does.
FAKE_DOCKER = """#!/usr/bin/env bash
case "$1" in
  image)
    if [[ "$*" == *.Id* ]]; then echo "$IMAGE_ID"
    else echo '["bash","/factory/tools/start-sfe.sh"]'; fi
    ;;
  run)
    shift
    if [[ -n "${DOCKER_RUN_SLEEPS:-}" ]]; then
      sleep 30 &
      trap 'kill $!; exit 130' INT
      touch "$DOCKER_RUN_SLEEPS"
      wait
    fi
    {
      printf '%s\\n' "$@"
      echo "commit=$FACTORY_EVAL_COMMIT"
      echo "changes=$FACTORY_EVAL_CHANGES_NOT_COMMITTED"
      echo "started=$FACTORY_EVAL_STARTED_AT"
    } > "$DOCKER_RUN"
    for arg in "$@"; do
      if [[ "$arg" == *:/home/sfe/run ]]; then
        run_folder="${arg%:/home/sfe/run}"
        echo '{"eval_cases": []}' > "$run_folder/summary.json"
        mkdir -p "$run_folder/transcripts/quality-reviewer/skips-last-item/1"
        touch "$run_folder/transcripts/quality-reviewer/skips-last-item/1/agents.jsonl"
      fi
    done
    ;;
esac
"""

# Hands back second 25 of a minute on its first call, and second 26 on every call after
# it, in the format the eval scripts ask for.
FAKE_DATE = """#!/usr/bin/env bash
calls=$(( $(cat "$DATE_CALLS" 2>/dev/null || echo 0) + 1 ))
echo "$calls" > "$DATE_CALLS"
second=$(( calls == 1 ? 25 : 26 ))
echo "2026-12-02T00:40:${second}Z 20261202T0040${second}Z"
"""


def script_environment(tmp_path: Path) -> dict[str, str]:
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir(exist_ok=True)
    for name, script in {"docker": FAKE_DOCKER, "gh": "echo token\n"}.items():
        (bin_folder / name).write_text(script)
        (bin_folder / name).chmod(0o755)
    env_file = tmp_path / ".env"
    runs_folder = tmp_path / "runs"
    env_file.write_text(
        f"FACTORY_CLAUDE_CODE_OAUTH_TOKEN=token\nFACTORY_RUNS_FOLDER={runs_folder}\n"
    )
    return {
        **{
            name: value
            for name, value in os.environ.items()
            if name not in REPO_ENV_VARS and name != "FACTORY_TEST_MODEL"
        },
        "PATH": f"{bin_folder}:{os.environ['PATH']}",
        "XDG_DATA_HOME": str(tmp_path / "data"),
        "FACTORY_ENV_FILE": str(env_file),
        "DOCKER_RUN": str(tmp_path / "docker-run"),
        "IMAGE_ID": IMAGE_ID,
        "FACTORY_TEST_MODEL": "claude-haiku-5-5",
    }


def factory_checkout(tmp_path: Path) -> Path:
    """A checkout of the factory's repo that holds the scripts and the .gitignore."""
    checkout = tmp_path / "factory"
    (checkout / "tools").mkdir(parents=True)
    (checkout / "evals").mkdir()
    run_git("init", "--quiet", cwd=checkout)
    shutil.copy(REPO_ROOT / "tools" / "run-sfe.sh", checkout / "tools")
    for script in ("run-evals.sh", "accept-eval-run.sh"):
        shutil.copy(EVALS / script, checkout / "evals")
    shutil.copy(REPO_ROOT / ".gitignore", checkout)
    commit_file(checkout, "README.md", "The factory.\n")
    return checkout


def run_script(script: Path, *args: str, environment: dict[str, str]) -> None:
    asyncio.run(run_in(script, list(args), environment))


async def run_in(script: Path, args: list[str], environment: dict[str, str]) -> None:
    bash = shutil.which("bash")
    assert bash is not None
    process = await asyncio.create_subprocess_exec(
        bash,
        str(script),
        *args,
        env=environment,
        cwd=script.parent,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await process.communicate()
    assert process.returncode == 0, stderr.decode()


def test_eval_run_records_the_factory_code_it_ran(tmp_path: Path) -> None:
    checkout = factory_checkout(tmp_path)
    (checkout / "evals" / "notes.md").write_text("Not committed.\n")
    environment = script_environment(tmp_path)

    run_script(checkout / "evals" / "run-evals.sh", "core", environment=environment)

    docker_run = (tmp_path / "docker-run").read_text().splitlines()
    commit = run_git("rev-parse", "HEAD", cwd=checkout)
    # TD-45.
    assert f"commit={commit}" in docker_run
    assert "changes=1" in docker_run
    assert "--env" in docker_run
    assert "FACTORY_EVAL_COMMIT" in docker_run
    # TR-38: each role runs on its own model.
    assert "FACTORY_TEST_MODEL" not in docker_run


def pytest_arguments(tmp_path: Path) -> list[str]:
    """What `docker run` got after the SFE's image, which goes to pytest."""
    # The last 3 lines are the variables the eval run gets.
    arguments = (tmp_path / "docker-run").read_text().splitlines()[:-3]
    return arguments[arguments.index(IMAGE_ID) + 1 :]


@pytest.mark.parametrize(
    ("run", "markers"),
    [
        ("core", "default and core"),
        ("extended", "default and not regression"),
        ("full", "default"),
    ],
)
def test_eval_run_picks_each_default_test_of_its_run(
    tmp_path: Path, run: str, markers: str
) -> None:
    checkout = factory_checkout(tmp_path)

    run_script(
        checkout / "evals" / "run-evals.sh",
        run,
        environment=script_environment(tmp_path),
    )

    # TR-48, TD-49: pytest runs the eval's tests, 8 at once, picking each eval case's
    # default kind of run in the eval cases the run names.
    assert pytest_arguments(tmp_path) == [
        "-p",
        "no:cacheprovider",
        "--rootdir",
        "/factory",
        "-n",
        "8",
        "-m",
        markers,
        "/factory/evals/test_evals.py",
    ]


@pytest.mark.parametrize("args", [[], ["-m", "terms"]], ids=["none", "pytest's"])
def test_eval_run_without_its_run_named_fails(tmp_path: Path, args: list[str]) -> None:
    checkout = factory_checkout(tmp_path)

    # TR-49.
    with pytest.raises(AssertionError, match=r"Usage: .* core\|extended\|full"):
        run_script(
            checkout / "evals" / "run-evals.sh",
            *args,
            environment=script_environment(tmp_path),
        )
    assert not (tmp_path / "docker-run").exists()


def test_eval_run_passes_its_arguments_on_to_pytest(tmp_path: Path) -> None:
    checkout = factory_checkout(tmp_path)

    run_script(
        checkout / "evals" / "run-evals.sh",
        "extended",
        "-m",
        "terms and role",
        "--ablation",
        environment=script_environment(tmp_path),
    )

    # TD-49: the arguments come after the script's own -m, so their -m is the one pytest
    # takes.
    assert pytest_arguments(tmp_path)[-5:] == [
        "default and not regression",
        "/factory/evals/test_evals.py",
        "-m",
        "terms and role",
        "--ablation",
    ]


def test_eval_run_is_copied_into_scratch(tmp_path: Path) -> None:
    checkout = factory_checkout(tmp_path)
    environment = script_environment(tmp_path)

    run_script(checkout / "evals" / "run-evals.sh", "core", environment=environment)

    [scratch] = (checkout / "evals" / "scratch").iterdir()
    started = next(
        line.removeprefix("started=")
        for line in (tmp_path / "docker-run").read_text().splitlines()
        if line.startswith("started=")
    )
    # TD-45: a checkout with no changes not committed.
    assert "changes=0" in (tmp_path / "docker-run").read_text().splitlines()
    # TD-483-1: the summary and its transcripts are in one scratch folder, named by the
    # start time, so accepting the eval run keeps them under the same name.
    assert scratch.name == started.replace("-", "").replace(":", "")
    assert json.loads((scratch / "summary.json").read_text()) == {"eval_cases": []}
    transcripts = scratch / "transcripts" / "quality-reviewer" / "skips-last-item"
    assert (transcripts / "1" / "agents.jsonl").is_file()


def test_eval_run_started_in_the_second_of_another_takes_the_next(
    tmp_path: Path,
) -> None:
    checkout = factory_checkout(tmp_path)
    environment = script_environment(tmp_path)
    (tmp_path / "bin" / "date").write_text(FAKE_DATE)
    (tmp_path / "bin" / "date").chmod(0o755)
    environment["DATE_CALLS"] = str(tmp_path / "date-calls")
    scratch = checkout / "evals" / "scratch"
    earlier = scratch / "20261202T004025Z"
    earlier.mkdir(parents=True)
    (earlier / "summary.json").write_text('{"eval_cases": ["earlier"]}\n')

    run_script(checkout / "evals" / "run-evals.sh", "core", environment=environment)

    # TR-39: an eval run's summary is never written over by another's, even one
    # started in the same second.
    assert sorted(p.name for p in scratch.iterdir()) == [
        "20261202T004025Z",
        "20261202T004026Z",
    ]
    assert [p.name for p in earlier.iterdir()] == ["summary.json"]
    assert "earlier" in (earlier / "summary.json").read_text()
    assert (scratch / "20261202T004026Z" / "summary.json").is_file()


def test_eval_run_stopped_by_ctrl_c_leaves_no_scratch_folder(tmp_path: Path) -> None:
    checkout = factory_checkout(tmp_path)
    sleeping = tmp_path / "docker-run-sleeping"
    environment = script_environment(tmp_path) | {"DOCKER_RUN_SLEEPS": str(sleeping)}
    scratch = checkout / "evals" / "scratch"

    code = asyncio.run(
        stopped_by_ctrl_c(checkout / "evals" / "run-evals.sh", environment)
    )

    # Bug: an eval run stopped with Ctrl-C left an empty scratch folder, which
    # accept-eval-run.sh then kept as an eval run with no summary.
    assert code != 0
    assert list(scratch.iterdir()) == []


async def stopped_by_ctrl_c(script: Path, environment: dict[str, str]) -> int | None:
    """Runs the script, and sends SIGINT to its process group, as Ctrl-C does, once
    docker run is sleeping. Hands back the script's exit code."""
    bash = shutil.which("bash")
    assert bash is not None
    process = await asyncio.create_subprocess_exec(
        bash,
        str(script),
        "core",
        env=environment,
        cwd=script.parent,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True,
    )
    sleeping = Path(environment["DOCKER_RUN_SLEEPS"])
    for _ in range(200):
        if await asyncio.to_thread(sleeping.exists):
            break
        await asyncio.sleep(0.05)
    os.killpg(process.pid, signal.SIGINT)
    return await process.wait()


def test_empty_scratch_folder_isnt_accepted(tmp_path: Path) -> None:
    checkout = factory_checkout(tmp_path)
    scratch = checkout / "evals" / "scratch" / "20261202T004022Z"
    scratch.mkdir(parents=True)

    # Bug: an empty scratch folder was kept as an eval run with no summary.
    with pytest.raises(AssertionError, match="holds no eval run to keep"):
        run_script(
            checkout / "evals" / "accept-eval-run.sh",
            str(scratch),
            environment=script_environment(tmp_path),
        )
    assert not (checkout / "evals" / "results").exists()


def test_accepted_eval_run_keeps_its_summary_and_its_transcripts(
    tmp_path: Path,
) -> None:
    checkout = factory_checkout(tmp_path)
    scratch = checkout / "evals" / "scratch" / "20261202T004022Z"
    (scratch / "transcripts" / "doc-reviewer").mkdir(parents=True)
    (scratch / "transcripts" / "doc-reviewer" / "s.jsonl").write_text("{}\n")
    (scratch / "summary.json").write_text("{}\n")

    run_script(
        checkout / "evals" / "accept-eval-run.sh",
        str(scratch),
        environment=script_environment(tmp_path),
    )

    evals = checkout / "evals"
    summary = evals / "results" / "20261202T004022Z" / "summary.json"
    kept_transcripts = tmp_path / "data" / "software-factory" / "eval-transcripts"
    transcript = kept_transcripts / "20261202T004022Z" / "doc-reviewer" / "s.jsonl"
    # TD-44, TD-483-1.
    assert summary.is_file()
    assert transcript.is_file()
    assert not scratch.exists()
    assert not (summary.parent / "transcripts").exists()
    assert not (evals / "transcripts").exists()
    # TD-44.
    run_git("add", "--all", cwd=checkout)
    staged = run_git("diff", "--cached", "--name-only", cwd=checkout).splitlines()
    assert staged == ["evals/results/20261202T004022Z/summary.json"]
