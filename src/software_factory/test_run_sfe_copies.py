"""Tests of the image ID that tools/run-sfe.sh records, and of the copies folder it
gives each run, with stand-ins for docker and gh on the PATH."""

import asyncio
import itertools
import json
import os
import shutil
import stat
from pathlib import Path

from software_factory import test_run_sfe
from software_factory.git.command import REPO_ENV_VARS
from software_factory.test_run_sfe import run_folder

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe.main_version

IMAGE_ID = "sha256:4f1c2a9e8b7d6c5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b9c8d7e6f5a4b3c2d1e"
COPIES_MOUNT = "/home/sfe/copies"

# `docker image inspect` with a format that reads .Id prints IMAGE_ID. With any other
# format it prints the image's entrypoint, which is the start script, or its factory
# version, which is in the file IMAGE_VERSION_FILE names.
# `docker run` writes its arguments to the file DOCKER_ARGS names, one a line. When
# LEAVE_A_COPY is set, it writes a file into the folder mounted at COPIES_MOUNT, as a
# run that stops partway leaves its copies. It exits with DOCKER_EXIT, else 0.
FAKE_DOCKER = """#!/usr/bin/env bash
case "$1" in
  image)
    if [[ "$*" == *.Id* ]]; then echo "$IMAGE_ID"; exit 0; fi
    if [[ "$*" == *Entrypoint* ]]; then echo '["bash","/factory/tools/start-sfe.sh"]'
    else cat "$IMAGE_VERSION_FILE"; fi
    ;;
  run)
    shift
    printf '%s\\n' "$@" > "$DOCKER_ARGS"
    if [[ -n "${LEAVE_A_COPY:-}" ]]; then
      previous=""
      for arg in "$@"; do
        if [[ "$previous" == --volume && "$arg" == *":$COPIES_MOUNT" ]]; then
          mkdir -p "${arg%:*}/working-copy"
          echo "Not committed yet." > "${arg%:*}/working-copy/notes.txt"
        fi
        previous="$arg"
      done
    fi
    exit "${DOCKER_EXIT:-0}"
    ;;
esac
"""


def run_sfe(
    tmp_path: Path, *args: str, docker_exit: int = 0, leave_a_copy: bool = False
) -> tuple[int, list[str]]:
    """Runs run-sfe.sh in the clone of the factory's repo, and hands back its exit code
    and the arguments it gave `docker run`."""
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir()
    for name, script in {
        "docker": FAKE_DOCKER,
        "gh": "echo token-for-github\n",
    }.items():
        (bin_folder / name).write_text(script)
        (bin_folder / name).chmod(0o755)
    env_file = tmp_path / ".env"
    env_file.write_text("FACTORY_CLAUDE_CODE_OAUTH_TOKEN=token\n")
    docker_args = tmp_path / "docker-args"
    environment = {
        **{
            name: value
            for name, value in os.environ.items()
            if name not in REPO_ENV_VARS
        },
        "PATH": f"{bin_folder}:{os.environ['PATH']}",
        "FACTORY_ENV_FILE": str(env_file),
        "DOCKER_ARGS": str(docker_args),
        "DOCKER_EXIT": str(docker_exit),
        "IMAGE_ID": IMAGE_ID,
        "COPIES_MOUNT": COPIES_MOUNT,
        "IMAGE_VERSION_FILE": str(tmp_path / "image-version"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
    }
    if leave_a_copy:
        environment["LEAVE_A_COPY"] = "1"
    bash = shutil.which("bash")
    assert bash is not None
    run_sfe_script = tmp_path / "factory-repo" / "tools" / "run-sfe.sh"
    returncode = asyncio.run(
        run_script(bash, [str(run_sfe_script), *args], environment, tmp_path)
    )
    return returncode, docker_args.read_text().splitlines()


async def run_script(
    bash: str, args: list[str], environment: dict[str, str], cwd: Path
) -> int:
    process = await asyncio.create_subprocess_exec(
        bash,
        *args,
        env=environment,
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    await process.communicate()
    assert process.returncode is not None
    return process.returncode


def runs_folder(tmp_path: Path) -> Path:
    return tmp_path / "data" / "software-factory" / "runs"


def copies_volume(docker_args: list[str]) -> Path:
    """The folder on the machine that `docker run` mounts at COPIES_MOUNT."""
    [source] = [
        Path(arg.removesuffix(f":{COPIES_MOUNT}"))
        for previous, arg in itertools.pairwise(docker_args)
        if previous == "--volume" and arg.endswith(f":{COPIES_MOUNT}")
    ]
    return source


def test_records_the_id_of_the_image_the_sfe_starts_from(tmp_path: Path) -> None:
    returncode, docker_args = run_sfe(tmp_path, "example-org/example-repo", "1")

    assert returncode == 0
    folder = run_folder(runs_folder(tmp_path))
    run = json.loads((folder / "run.json").read_text())
    # TR-381-6: the ID recorded is the one the SFE is started from.
    assert run["image_id"] == IMAGE_ID
    assert docker_args[-3:] == [IMAGE_ID, "example-org/example-repo", "1"]


def test_mounts_a_copies_folder_next_to_the_run_folder(tmp_path: Path) -> None:
    returncode, docker_args = run_sfe(
        tmp_path, "example-org/example-repo", "1", leave_a_copy=True
    )

    assert returncode == 0
    folders = sorted(runs_folder(tmp_path).iterdir())
    [folder] = [path for path in folders if not path.name.endswith("-copies")]
    holder = folder.parent / f"{folder.name}-copies"
    # TD-381-1: the SFE mounts a folder in the holder next to the run folder, at a
    # path that's the same for every run.
    copies = copies_volume(docker_args)
    assert copies.parent == holder
    # TD-381-1: a run that leaves copies keeps them on the machine's disk.
    assert (copies / "working-copy" / "notes.txt").exists()


def test_only_the_owner_can_open_the_holder_of_a_runs_copies(tmp_path: Path) -> None:
    returncode, docker_args = run_sfe(
        tmp_path, "example-org/example-repo", "1", leave_a_copy=True
    )

    assert returncode == 0
    holder = copies_volume(docker_args).parent
    # TR-521-1.
    assert stat.S_IMODE(holder.stat().st_mode) == 0o700


def test_a_run_that_leaves_its_copies_folder_empty_leaves_no_holder(
    tmp_path: Path,
) -> None:
    returncode, docker_args = run_sfe(tmp_path, "example-org/example-repo", "1")

    assert returncode == 0
    # TR-522-1: the run's copies folder is empty, so the folder that holds it is gone.
    copies = copies_volume(docker_args)
    assert not copies.parent.exists()
    assert [path.name for path in runs_folder(tmp_path).iterdir()] == [
        run_folder_name(docker_args)
    ]


def test_a_failed_run_that_leaves_its_copies_folder_empty_leaves_no_holder(
    tmp_path: Path,
) -> None:
    returncode, docker_args = run_sfe(
        tmp_path, "example-org/example-repo", "1", docker_exit=3
    )

    assert returncode != 0
    # TR-522-1: an SFE that ends with an error still ends, so the folder goes too.
    copies = copies_volume(docker_args)
    assert not copies.parent.exists()


def run_folder_name(docker_args: list[str]) -> str:
    [name] = [
        arg.removeprefix("FACTORY_RUN_FOLDER=")
        for arg in docker_args
        if arg.startswith("FACTORY_RUN_FOLDER=")
    ]
    return name
