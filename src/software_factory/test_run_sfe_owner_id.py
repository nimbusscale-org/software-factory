"""Tests of how tools/run-sfe.sh and tools/build-sfe.sh make one image work for each
owner's user ID, with stand-ins for docker, gh and id on the PATH."""

import asyncio
import itertools
import os
import shutil
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from software_factory import test_run_sfe
from software_factory.git.command import REPO_ENV_VARS
from software_factory.test_run_sfe_resume import (
    FAKE_GH,
    REPO,
    RUN_IMAGE_ID,
    make_run,
    run_script,
)

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the stand-in factory repo the scripts run in.
main_version = test_run_sfe.main_version

LATEST_IMAGE_ID = "sha256:" + "b2" * 32
START_SCRIPT_ENTRYPOINT = '["bash","/factory/tools/start-sfe.sh"]'
# The entrypoint of an image from before the start script.
OLD_ENTRYPOINT = '["/opt/sfe/venv/bin/run"]'
# Neither is root's, nor one of the IDs from 64000 up that the image gives its users.
OWNER_IDS = ("501", "1003")

# `docker image inspect` prints the image's ID, its entrypoint or its factory version,
# whichever the format asks for. An image has no other label, so any other format prints
# an empty line.
# `docker run` and `docker build` each write their arguments, one a line, to a file in
# the folder RECORDS names.
FAKE_DOCKER = """#!/usr/bin/env bash
case "$1" in
  image)
    case "$*" in
      *.Id*)
        for arg in "$@"; do
          if [[ "$arg" == sha256:* ]]; then echo "$arg"; exit 0; fi
        done
        echo "$LATEST_IMAGE_ID"
        ;;
      *Entrypoint*) echo "$IMAGE_ENTRYPOINT" ;;
      *software-factory.version*) cat "$IMAGE_VERSION_FILE" ;;
      *) echo ;;
    esac
    ;;
  build)
    cat > /dev/null
    printf '%s\\n' "$@" > "$RECORDS/build"
    ;;
  run)
    printf '%s\\n' "$@" > "$RECORDS/run"
    ;;
esac
"""

# `id -u` prints the owner's user ID. Any other call goes to the real id.
FAKE_ID = """#!/usr/bin/env bash
case "$*" in
  -u | --user) echo "$OWNER_ID" ;;
  *) exec {real_id} "$@" ;;
esac
"""


@dataclass(frozen=True)
class Ended:
    """How a call of a script ended."""

    returncode: int
    stderr: str
    # The arguments it gave `docker run` and `docker build`, or None for one it didn't
    # call.
    run_args: list[str] | None
    build_args: list[str] | None


def call_script(
    tmp_path: Path,
    script: str,
    *args: str,
    owner_id: str = OWNER_IDS[0],
    entrypoint: str = START_SCRIPT_ENTRYPOINT,
) -> Ended:
    """Runs a script of the stand-in repo's tools/ as an owner with the user ID
    `owner_id`, on a machine whose images have the entrypoint `entrypoint`."""
    bash = shutil.which("bash")
    real_id = shutil.which("id")
    assert bash is not None
    assert real_id is not None
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir(exist_ok=True)
    for name, text in {
        "docker": FAKE_DOCKER,
        "gh": FAKE_GH,
        "id": FAKE_ID.replace("{real_id}", real_id),
    }.items():
        (bin_folder / name).write_text(text)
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
            if name not in {*REPO_ENV_VARS, "SFE_UID", "SFE_COMMAND"}
        },
        "PATH": f"{bin_folder}:{os.environ['PATH']}",
        "FACTORY_ENV_FILE": str(env_file),
        "XDG_DATA_HOME": str(tmp_path / "data"),
        "IMAGE_VERSION_FILE": str(tmp_path / "image-version"),
        "IMAGE_ENTRYPOINT": entrypoint,
        "LATEST_IMAGE_ID": LATEST_IMAGE_ID,
        "OWNER_ID": owner_id,
        "RECORDS": str(records),
    }
    path = tmp_path / "factory-repo" / "tools" / script
    returncode, stderr = asyncio.run(
        run_script(bash, [str(path), *args], environment, tmp_path)
    )

    def recorded(command: str) -> list[str] | None:
        record = records / command
        return record.read_text().splitlines() if record.exists() else None

    return Ended(returncode, stderr, recorded("run"), recorded("build"))


def container_variables(run_args: list[str]) -> dict[str, str]:
    """The variables that `docker run` was given with a value, by name."""
    return dict(
        value.split("=", 1)
        for flag, value in itertools.pairwise(run_args)
        if flag == "--env" and "=" in value
    )


@pytest.mark.parametrize("owner_id", OWNER_IDS)
@pytest.mark.parametrize(
    ("options", "command"),
    [
        ([], None),
        (["--review"], "/opt/sfe/venv/bin/review"),
        (["--plan"], "/opt/sfe/venv/bin/plan"),
        (["--entrypoint", "/opt/sfe/venv/bin/pytest"], "/opt/sfe/venv/bin/pytest"),
    ],
)
def test_starts_the_same_image_for_each_owner(
    tmp_path: Path, owner_id: str, options: list[str], command: str | None
) -> None:
    ended = call_script(tmp_path, "run-sfe.sh", *options, REPO, "5", owner_id=owner_id)

    assert ended.returncode == 0, ended.stderr
    assert ended.run_args is not None
    variables = container_variables(ended.run_args)
    # TR-689-1: the start script gets the owner's user ID and the command to run.
    assert variables["SFE_UID"] == owner_id
    assert variables.get("SFE_COMMAND") == command
    # TR-689-1: Docker's own --entrypoint would skip the start script.
    assert not any(arg.startswith("--entrypoint") for arg in ended.run_args)
    image_at = ended.run_args.index(LATEST_IMAGE_ID)
    assert ended.run_args[image_at + 1 :] == [REPO, "5"]


@pytest.mark.parametrize(
    "options",
    [[], ["--review"], ["--plan"], ["--entrypoint", "/opt/sfe/venv/bin/pytest"]],
)
@pytest.mark.parametrize("choice", ["--factory", "--image"])
def test_refuses_an_image_with_no_start_script(
    tmp_path: Path, choice: str, options: list[str]
) -> None:
    chosen = {
        "--factory": str(tmp_path / "factory-repo"),
        "--image": "software-factory-sfe:0123456789ab",
    }[choice]

    ended = call_script(
        tmp_path,
        "run-sfe.sh",
        choice,
        chosen,
        *options,
        REPO,
        "5",
        entrypoint=OLD_ENTRYPOINT,
    )

    # TR-689-1: an image with no start script can't take on the owner's user ID, so no
    # SFE starts from it, and the owner is told how to build it again.
    assert ended.returncode != 0
    assert ended.run_args is None
    assert "start script" in ended.stderr
    assert "tools/build-sfe.sh" in ended.stderr


@pytest.mark.parametrize("entrypoint", [OLD_ENTRYPOINT, START_SCRIPT_ENTRYPOINT])
def test_resumes_a_run_whatever_its_images_entrypoint(
    tmp_path: Path, entrypoint: str
) -> None:
    make_run(tmp_path)

    ended = call_script(
        tmp_path, "run-sfe.sh", "--resume", REPO, "1", entrypoint=entrypoint
    )

    # FR-381-1: the run is carried on, from an image with no start script too.
    assert ended.returncode == 0, ended.stderr
    assert ended.run_args is not None
    image_at = ended.run_args.index(RUN_IMAGE_ID)
    assert ended.run_args[image_at + 1 :] == ["--resume", REPO, "1"]
    # TR-689-1.
    variables = container_variables(ended.run_args)
    assert variables["SFE_UID"] == OWNER_IDS[0]
    assert "SFE_COMMAND" not in variables


def test_builds_the_same_image_whoever_builds_it(tmp_path: Path) -> None:
    builds = [
        call_script(tmp_path, "build-sfe.sh", owner_id=owner_id)
        for owner_id in OWNER_IDS
    ]

    for build in builds:
        assert build.returncode == 0, build.stderr
        assert build.build_args is not None
    # TR-689-1: the image holds nothing of the user ID of whoever built it.
    assert builds[0].build_args == builds[1].build_args
