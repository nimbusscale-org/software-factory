"""Tests of how tools/run-sfe.sh frees its issue's SFE slot, with stand-ins for docker
and gh on the PATH."""

import asyncio
import os
import shutil
from pathlib import Path

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.git.command import REPO_ENV_VARS
from software_factory.test_run_sfe_resume import FAKE_GH, REPO, make_run

TOOLS = Path(__file__).parents[2] / "tools"
LATEST_IMAGE_ID = "sha256:" + "b2" * 32
RUNNING_ID = "c0ffee5e1ec7"
# How long the stand-in for `docker run` waits for the slot to be freed.
SLOT_WAIT_SECONDS = 15

# `docker image inspect` with a format that reads .Id prints the image ID it was given,
# or LATEST_IMAGE_ID for an image's name. With another format it prints the start
# script's entrypoint or the version in IMAGE_VERSION_FILE.
# `docker ps` prints RUNNING_ID, for any filter, while `docker run` runs, and
# SFES_RUNNING more IDs when it filters on the label software-factory.version.
# `docker run` waits up to SLOT_WAIT_SECONDS for the folder RESERVATIONS names to have
# no file, then writes "freed" or "held" to SLOT_AT_RUN, and exits with 0.
FAKE_DOCKER = """#!/usr/bin/env bash
case "$1" in
  image)
    if [[ "$*" == *.Id* ]]; then
      for arg in "$@"; do
        if [[ "$arg" == sha256:* ]]; then echo "$arg"; exit 0; fi
      done
      echo "$LATEST_IMAGE_ID"
    elif [[ "$*" == *Entrypoint* ]]; then echo '["bash","/factory/tools/start-sfe.sh"]'
    else cat "$IMAGE_VERSION_FILE"; fi
    ;;
  build)
    cat > /dev/null
    ;;
  ps)
    if [[ -e "$DOCKER_RUNNING" ]]; then echo "$RUNNING_ID"; fi
    if [[ "$*" == *label=software-factory.version* ]]; then
      for ((i = 0; i < ${SFES_RUNNING:-0}; i++)); do printf 'beef%08d\\n' "$i"; done
    fi
    ;;
  run)
    touch "$DOCKER_RUNNING"
    state=held
    for ((i = 0; i < SLOT_WAIT_SECONDS * 10; i++)); do
      if [[ -z "$(ls -A "$RESERVATIONS" 2>/dev/null)" ]]; then state=freed; break; fi
      sleep 0.1
    done
    echo "$state" > "$SLOT_AT_RUN"
    rm "$DOCKER_RUNNING"
    ;;
esac
"""


@pytest.fixture(autouse=True)
def factory_repo(tmp_path: Path) -> Path:
    """Makes a clone of the factory's repo that holds the scripts in tools, with a bare
    repo as its origin, and an image built from main."""
    seed = tmp_path / "factory-seed"
    (seed / "tools").mkdir(parents=True)
    run_git("init", "--quiet", cwd=seed)
    for script in TOOLS.glob("*.sh"):
        shutil.copy(script, seed / "tools" / script.name)
    commit_file(seed, "README.md", "The factory.\n")
    run_git("clone", "--quiet", "--bare", str(seed), "origin.git", cwd=tmp_path)
    run_git("clone", "--quiet", "origin.git", "factory-repo", cwd=tmp_path)
    clone = tmp_path / "factory-repo"
    version = run_git("rev-parse", "--short=12", "HEAD", cwd=clone)
    (tmp_path / "image-version").write_text(f"{version}\n")
    return clone


def environment(tmp_path: Path, sfes_running: int) -> dict[str, str]:
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir(exist_ok=True)
    for name, script in {"docker": FAKE_DOCKER, "gh": FAKE_GH}.items():
        (bin_folder / name).write_text(script)
        (bin_folder / name).chmod(0o755)
    env_file = tmp_path / ".env"
    env_file.write_text("FACTORY_CLAUDE_CODE_OAUTH_TOKEN=token\n")
    data = tmp_path / "data"
    return {
        **{
            name: value
            for name, value in os.environ.items()
            if name not in REPO_ENV_VARS and name != "FACTORY_SFES_AT_ONCE"
        },
        "PATH": f"{bin_folder}:{os.environ['PATH']}",
        "FACTORY_ENV_FILE": str(env_file),
        "XDG_DATA_HOME": str(data),
        "IMAGE_VERSION_FILE": str(tmp_path / "image-version"),
        "LATEST_IMAGE_ID": LATEST_IMAGE_ID,
        "RUNNING_ID": RUNNING_ID,
        "SFES_RUNNING": str(sfes_running),
        "DOCKER_RUNNING": str(tmp_path / "docker-running"),
        "RESERVATIONS": str(data / "software-factory" / "runs-sfe-slot-reservations"),
        "SLOT_AT_RUN": str(tmp_path / "slot-at-run"),
        "SLOT_WAIT_SECONDS": str(SLOT_WAIT_SECONDS),
    }


async def run_script(
    args: list[str], environment: dict[str, str], cwd: Path
) -> tuple[int, str]:
    bash = shutil.which("bash")
    assert bash is not None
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


def tool(tmp_path: Path, script: str, *args: str, sfes_running: int = 0) -> str:
    """Runs a script in the clone's tools, and hands back what it printed on stderr,
    once it's checked that the script succeeded."""
    path = tmp_path / "factory-repo" / "tools" / script
    returncode, stderr = asyncio.run(
        run_script([str(path), *args], environment(tmp_path, sfes_running), tmp_path)
    )
    assert returncode == 0, stderr
    return stderr


def slot_at_run(tmp_path: Path) -> str:
    return (tmp_path / "slot-at-run").read_text().strip()


def test_a_run_frees_its_slot_while_its_sfe_runs(tmp_path: Path) -> None:
    tool(tmp_path, "wait-and-reserve-sfe-slot.sh", REPO, "1")

    tool(tmp_path, "run-sfe.sh", REPO, "1")

    # FR-630-2: once its SFE has started, the run supervisor no longer holds a slot.
    assert slot_at_run(tmp_path) == "freed"


def test_a_resume_frees_its_slot_while_its_sfe_runs(tmp_path: Path) -> None:
    make_run(tmp_path)
    tool(tmp_path, "wait-and-reserve-sfe-slot.sh", REPO, "1")

    tool(tmp_path, "run-sfe.sh", "--resume", REPO, "1")

    # FR-630-2.
    assert slot_at_run(tmp_path) == "freed"


def test_a_run_starts_while_more_sfes_run_than_the_limit(tmp_path: Path) -> None:
    tool(tmp_path, "wait-and-reserve-sfe-slot.sh", REPO, "1")

    tool(tmp_path, "run-sfe.sh", REPO, "1", sfes_running=6)

    # FR-630-4: the run starts without checking the limit, and still frees its slot.
    assert slot_at_run(tmp_path) == "freed"


def test_a_resume_starts_while_more_sfes_run_than_the_limit(tmp_path: Path) -> None:
    make_run(tmp_path)
    tool(tmp_path, "wait-and-reserve-sfe-slot.sh", REPO, "1")

    tool(tmp_path, "run-sfe.sh", "--resume", REPO, "1", sfes_running=6)

    # FR-630-4.
    assert slot_at_run(tmp_path) == "freed"
