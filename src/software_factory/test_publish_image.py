"""Tests of when .github/workflows/publish-image.yml runs and what it may do, and of the
option of tools/build-sfe.sh that it publishes the SFE's image with."""

import asyncio
import os
import shutil
from typing import TYPE_CHECKING

import yaml

from software_factory import test_run_sfe
from software_factory.git.command import REPO_ENV_VARS
from software_factory.test_ci_merge_queue import REPO
from software_factory.test_run_sfe_resume import run_script

if TYPE_CHECKING:
    from pathlib import Path

# The autouse fixture that makes the clone of the factory's repo the script runs in.
main_version = test_run_sfe.main_version

WORKFLOW = REPO / ".github" / "workflows" / "publish-image.yml"
IMAGE = "ghcr.io/owner/image"

# Writes its arguments, one a line, to the file DOCKER_ARGS names.
FAKE_DOCKER = """#!/usr/bin/env bash
cat > /dev/null
printf '%s\\n' "$@" > "$DOCKER_ARGS"
"""


def workflow() -> dict[object, object]:
    data: object = yaml.safe_load(WORKFLOW.read_text())
    assert isinstance(data, dict)
    return data


def test_runs_only_on_a_push_to_main() -> None:
    # AD-689-1: the image is built from main. PyYAML reads the bare key `on` as True.
    assert workflow()[True] == {"push": {"branches": ["main"]}}


def test_may_publish_to_the_registry() -> None:
    # AD-689-1: GitHub's container registry takes an image only from a workflow whose
    # token can write packages.
    assert workflow()["permissions"] == {"contents": "read", "packages": "write"}


def test_publishes_the_image_under_its_version_and_latest(
    tmp_path: Path, main_version: str
) -> None:
    bash = shutil.which("bash")
    assert bash is not None
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir()
    (bin_folder / "docker").write_text(FAKE_DOCKER)
    (bin_folder / "docker").chmod(0o755)
    docker_args = tmp_path / "docker-args"
    environment = {
        **{
            name: value
            for name, value in os.environ.items()
            if name not in REPO_ENV_VARS
        },
        "PATH": f"{bin_folder}:{os.environ['PATH']}",
        "DOCKER_ARGS": str(docker_args),
    }
    script = tmp_path / "factory-repo" / "tools" / "build-sfe.sh"
    returncode, stderr = asyncio.run(
        run_script(bash, [str(script), "--publish", IMAGE], environment, tmp_path)
    )

    assert returncode == 0, stderr
    args = docker_args.read_text().splitlines()
    tags = [args[at + 1] for at, arg in enumerate(args) if arg == "--tag"]
    # AD-689-1: the build pushes the image to the registry, as its factory version and
    # as latest.
    assert "--push" in args
    assert tags == [f"{IMAGE}:{main_version}", f"{IMAGE}:latest"]
