"""Tests of evals/run-role-evals.sh and evals/accept-eval-run.sh, with stand-ins for
docker and gh on the PATH."""

import asyncio
import json
import os
import shutil
from pathlib import Path

from software_factory.conftest import commit_file, run_git
from software_factory.git.command import REPO_ENV_VARS

REPO_ROOT = Path(__file__).parents[3]
EVALS = REPO_ROOT / "evals"

# `docker image inspect` hands back this user's ID as the image's user's.
# `docker run` writes its arguments, and the values of the variables the eval run gets,
# to the file DOCKER_RUN names, one a line. Then it writes a summary and a transcript
# into the folder it mounts at /home/sfe/run, as an eval run does.
FAKE_DOCKER = """#!/usr/bin/env bash
case "$1" in
  image)
    id -u
    ;;
  run)
    shift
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
        "FACTORY_ENV_FILE": str(env_file),
        "DOCKER_RUN": str(tmp_path / "docker-run"),
        "FACTORY_TEST_MODEL": "claude-haiku-5-5",
    }


def factory_checkout(tmp_path: Path) -> Path:
    """A checkout of the factory's repo that holds the scripts and the .gitignore."""
    checkout = tmp_path / "factory"
    (checkout / "tools").mkdir(parents=True)
    (checkout / "evals").mkdir()
    run_git("init", "--quiet", cwd=checkout)
    shutil.copy(REPO_ROOT / "tools" / "run-sfe.sh", checkout / "tools")
    for script in ("run-role-evals.sh", "accept-eval-run.sh"):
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


def test_role_eval_run_records_the_factory_code_it_ran(tmp_path: Path) -> None:
    checkout = factory_checkout(tmp_path)
    (checkout / "evals" / "notes.md").write_text("Not committed.\n")
    environment = script_environment(tmp_path)

    run_script(checkout / "evals" / "run-role-evals.sh", environment=environment)

    docker_run = (tmp_path / "docker-run").read_text().splitlines()
    commit = run_git("rev-parse", "HEAD", cwd=checkout)
    # TD-45.
    assert f"commit={commit}" in docker_run
    assert "changes=1" in docker_run
    assert "--env" in docker_run
    assert "FACTORY_EVAL_COMMIT" in docker_run
    # TR-38: each role runs on its own model.
    assert "FACTORY_TEST_MODEL" not in docker_run


def test_role_eval_run_is_copied_into_scratch(tmp_path: Path) -> None:
    checkout = factory_checkout(tmp_path)
    environment = script_environment(tmp_path)

    run_script(checkout / "evals" / "run-role-evals.sh", environment=environment)

    [scratch] = (checkout / "evals" / "roles" / "scratch").iterdir()
    started = next(
        line.removeprefix("started=")
        for line in (tmp_path / "docker-run").read_text().splitlines()
        if line.startswith("started=")
    )
    # TD-45: a checkout with no changes not committed.
    assert "changes=0" in (tmp_path / "docker-run").read_text().splitlines()
    # TD-48: the summary and its transcripts are under the same name, the start time.
    assert scratch.name == started.replace("-", "").replace(":", "")
    assert json.loads((scratch / "summary.json").read_text()) == {"eval_cases": []}
    transcripts = scratch / "transcripts" / "quality-reviewer" / "skips-last-item"
    assert (transcripts / "1" / "agents.jsonl").is_file()


def test_eval_runs_one_after_another_each_get_a_scratch_folder(tmp_path: Path) -> None:
    checkout = factory_checkout(tmp_path)
    environment = script_environment(tmp_path)
    script = checkout / "evals" / "run-role-evals.sh"

    run_script(script, environment=environment)
    run_script(script, environment=environment)

    folders = list((checkout / "evals" / "roles" / "scratch").iterdir())
    # TR-39: an eval run's summary is never written over by another's, even one
    # started in the same second.
    assert len(folders) == 2
    for folder in folders:
        assert sorted(p.name for p in folder.iterdir()) == [
            "summary.json",
            "transcripts",
        ]


def test_accepted_eval_run_keeps_its_summary_and_its_transcripts(
    tmp_path: Path,
) -> None:
    checkout = factory_checkout(tmp_path)
    scratch = checkout / "evals" / "roles" / "scratch" / "20261202T004022Z"
    (scratch / "transcripts" / "doc-reviewer").mkdir(parents=True)
    (scratch / "transcripts" / "doc-reviewer" / "s.jsonl").write_text("{}\n")
    (scratch / "summary.json").write_text("{}\n")

    run_script(
        checkout / "evals" / "accept-eval-run.sh",
        str(scratch),
        environment=script_environment(tmp_path),
    )

    roles = checkout / "evals" / "roles"
    summary = roles / "results" / "20261202T004022Z" / "summary.json"
    transcript = roles / "transcripts" / "20261202T004022Z" / "doc-reviewer" / "s.jsonl"
    # TD-44, TD-48.
    assert summary.is_file()
    assert transcript.is_file()
    assert not scratch.exists()
    assert not (summary.parent / "transcripts").exists()
    # TD-44.
    run_git("add", "--all", cwd=checkout)
    staged = run_git("diff", "--cached", "--name-only", cwd=checkout).splitlines()
    assert staged == ["evals/roles/results/20261202T004022Z/summary.json"]
