"""Tests of tools/run-sfe.sh, with stand-ins for docker and gh on the PATH."""

import asyncio
import json
import os
import re
import shutil
from pathlib import Path

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.git.command import REPO_ENV_VARS

TOOLS = Path(__file__).parents[2] / "tools"

# The image's factory version is in the file IMAGE_VERSION_FILE names, and there's no
# image without the file. The image's user ID is this user's.
# `docker build` writes the factory version it was given to that file, and adds it to
# the file DOCKER_BUILDS names.
# `docker run` writes its arguments to the file DOCKER_ARGS names, one a line.
FAKE_DOCKER = """#!/usr/bin/env bash
case "$1" in
  image)
    [[ -f "$IMAGE_VERSION_FILE" ]] || exit 1
    if [[ "$4" == *sfe-uid* ]]; then id -u; else cat "$IMAGE_VERSION_FILE"; fi
    ;;
  build)
    cat > /dev/null
    for arg in "$@"; do
      if [[ "$arg" == FACTORY_VERSION=* ]]; then
        echo "${arg#FACTORY_VERSION=}" > "$IMAGE_VERSION_FILE"
        echo "${arg#FACTORY_VERSION=}" >> "$DOCKER_BUILDS"
      fi
    done
    ;;
  run)
    shift
    printf '%s\\n' "$@" > "$DOCKER_ARGS"
    ;;
esac
"""


@pytest.fixture(autouse=True)
def main_version(tmp_path: Path) -> str:
    """Makes a clone of the factory's repo that holds the scripts, with a bare repo as
    its origin, and an image built from main. Hands back main's factory version."""
    seed = tmp_path / "factory-seed"
    (seed / "tools").mkdir(parents=True)
    run_git("init", "--quiet", cwd=seed)
    for script in ("run-sfe.sh", "build-sfe.sh"):
        shutil.copy(TOOLS / script, seed / "tools" / script)
    commit_file(seed, "README.md", "The factory.\n")
    run_git("clone", "--quiet", "--bare", str(seed), "origin.git", cwd=tmp_path)
    run_git("clone", "--quiet", "origin.git", "factory-repo", cwd=tmp_path)
    version = run_git(
        "rev-parse", "--short=12", "HEAD", cwd=tmp_path / "factory-repo"
    ).strip()
    (tmp_path / "image-version").write_text(f"{version}\n")
    return version


def push_to_main(tmp_path: Path) -> str:
    """Pushes a commit to main on the origin, and hands back its factory version."""
    run_git("clone", "--quiet", "origin.git", "pusher", cwd=tmp_path)
    commit_file(tmp_path / "pusher", "CHANGES.md", "A change.\n")
    run_git("push", "--quiet", "origin", "main", cwd=tmp_path / "pusher")
    return run_git("rev-parse", "--short=12", "HEAD", cwd=tmp_path / "pusher").strip()


def built_versions(tmp_path: Path) -> list[str]:
    builds = tmp_path / "docker-builds"
    return builds.read_text().splitlines() if builds.exists() else []


def run_sfe(tmp_path: Path, env_file_text: str, *args: str) -> list[str]:
    """Runs run-sfe.sh in the clone of the factory's repo, and hands back the arguments
    it gave `docker run`."""
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir()
    for name, script in {
        "docker": FAKE_DOCKER,
        "gh": "echo token-for-github\n",
    }.items():
        (bin_folder / name).write_text(script)
        (bin_folder / name).chmod(0o755)
    env_file = tmp_path / ".env"
    env_file.write_text("FACTORY_CLAUDE_CODE_OAUTH_TOKEN=token\n" + env_file_text)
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
        "DOCKER_BUILDS": str(tmp_path / "docker-builds"),
        "IMAGE_VERSION_FILE": str(tmp_path / "image-version"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
    }
    bash = shutil.which("bash")
    assert bash is not None
    run_sfe_script = tmp_path / "factory-repo" / "tools" / "run-sfe.sh"
    asyncio.run(run_script(bash, [str(run_sfe_script), *args], environment, tmp_path))
    return docker_args.read_text().splitlines()


async def run_script(
    bash: str, args: list[str], environment: dict[str, str], cwd: Path
) -> None:
    process = await asyncio.create_subprocess_exec(
        bash,
        *args,
        env=environment,
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await process.communicate()
    assert process.returncode == 0, stderr.decode()


def run_folder(runs_folder: Path) -> Path:
    [folder] = runs_folder.iterdir()
    return folder


def test_makes_the_run_folder_in_the_folder_the_env_file_sets(tmp_path: Path) -> None:
    runs = tmp_path / "runs"

    docker_args = run_sfe(
        tmp_path, f"FACTORY_RUNS_FOLDER={runs}\n", "example-org/example-repo", "1"
    )

    folder = run_folder(runs)
    # FR-39.
    assert re.fullmatch(r"\d{8}T\d{6}Z-example-org-example-repo-1", folder.name)
    assert f"{folder}:/home/sfe/run" in docker_args
    assert f"FACTORY_RUN_FOLDER={folder.name}" in docker_args


def test_only_the_owner_can_open_the_run_folder(tmp_path: Path) -> None:
    run_sfe(tmp_path, "", "example-org/example-repo", "1")

    folder = run_folder(tmp_path / "data" / "software-factory" / "runs")
    # FR-91.
    assert folder.stat().st_mode & 0o777 == 0o700


def test_runs_folder_that_isnt_a_full_path_is_refused(tmp_path: Path) -> None:
    with pytest.raises(AssertionError, match="isn't a full path"):
        run_sfe(tmp_path, "FACTORY_RUNS_FOLDER=runs\n", "example-org/example-repo", "1")

    # Bug: a relative runs folder made a stray folder, and Docker then refused it.
    assert not (tmp_path / "runs").exists()


def test_makes_the_run_folder_in_the_default_folder(tmp_path: Path) -> None:
    run_sfe(tmp_path, "", "example-org/example-repo", "1")

    # FR-39.
    folder = run_folder(tmp_path / "data" / "software-factory" / "runs")
    assert (folder / "transcripts").is_dir()


@pytest.mark.parametrize("setting", ['"~/sfe-runs"', "~/sfe-runs"])
def test_runs_folder_can_start_from_the_home_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    run_sfe(
        tmp_path, f"FACTORY_RUNS_FOLDER={setting}\n", "example-org/example-repo", "1"
    )

    # FR-39.
    assert run_folder(tmp_path / "home" / "sfe-runs").is_dir()


def test_records_the_factory_version_and_the_command(
    tmp_path: Path, main_version: str
) -> None:
    run_sfe(tmp_path, "", "example-org/example-repo", "1")

    folder = run_folder(tmp_path / "data" / "software-factory" / "runs")
    run = json.loads((folder / "run.json").read_text())
    # FR-44.
    assert run["factory_version"] == main_version
    assert run["arguments"] == ["example-org/example-repo", "1"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", run["started_at"])
    # FR-45: without a checkout, the run folder holds no changes.
    assert not (folder / "factory-changes.diff").exists()


def test_keeps_the_factory_checkouts_changes(tmp_path: Path) -> None:
    factory = tmp_path / "factory"
    factory.mkdir()
    run_git("init", "--quiet", cwd=factory)
    (factory / ".gitignore").write_text(".env\n")
    commit_file(factory, "README.md", "The factory.\n")
    (factory / "README.md").write_text("The factory, changed.\n")
    (factory / "new.py").write_text("print('new')\n")
    (factory / ".env").write_text("SECRET=1\n")

    run_sfe(tmp_path, "", "--factory", str(factory), "example-org/example-repo", "1")

    folder = run_folder(tmp_path / "data" / "software-factory" / "runs")
    changes = (folder / "factory-changes.diff").read_text()
    # FR-45.
    assert "+The factory, changed." in changes
    assert "+print('new')" in changes
    assert "SECRET" not in changes
    # Bug: run from a git hook, the diff held the files of the hook's repo.
    changed_files = re.findall(r"^diff --git a/(\S+)", changes, re.MULTILINE)
    assert sorted(changed_files) == ["README.md", "new.py"]
    # FR-44, TD-24, TD-25.
    commit = run_git("rev-parse", "--short=12", "HEAD", cwd=factory).strip()
    assert json.loads((folder / "run.json").read_text())["factory_version"] == (
        f"{commit}-local"
    )


def test_review_runs_the_review_command(tmp_path: Path) -> None:
    docker_args = run_sfe(tmp_path, "", "--review", "example-org/example-repo", "5")

    folder = run_folder(tmp_path / "data" / "software-factory" / "runs")
    # FR-47.
    entrypoint = docker_args.index("--entrypoint")
    assert docker_args[entrypoint + 1] == "/opt/sfe/venv/bin/review"
    assert docker_args[-2:] == ["example-org/example-repo", "5"]
    # FR-39.
    assert re.fullmatch(r"\d{8}T\d{6}Z-review-example-org-example-repo-5", folder.name)


@pytest.mark.parametrize("command_flag", ["--review", "--plan"])
def test_command_flag_with_another_entrypoint_is_refused(
    tmp_path: Path, command_flag: str
) -> None:
    with pytest.raises(AssertionError, match="not both"):
        run_sfe(
            tmp_path,
            "",
            command_flag,
            "--entrypoint",
            "pytest",
            "example-org/example-repo",
            "5",
        )

    # Bug: a flag that picks a factory command, such as --review, with --entrypoint ran
    # pytest in a run folder named for the PR.
    assert not (tmp_path / "data" / "software-factory" / "runs").exists()


def test_builds_the_image_from_main_on_github_when_its_from_another_commit(
    tmp_path: Path,
) -> None:
    new_version = push_to_main(tmp_path)
    (tmp_path / "factory-repo" / "README.md").write_text("Changed, not committed.\n")

    run_sfe(tmp_path, "", "example-org/example-repo", "1")

    folder = run_folder(tmp_path / "data" / "software-factory" / "runs")
    # FR-101.
    assert built_versions(tmp_path) == [new_version]
    assert json.loads((folder / "run.json").read_text())["factory_version"] == (
        new_version
    )


def test_builds_the_image_from_main_when_theres_none(
    tmp_path: Path, main_version: str
) -> None:
    (tmp_path / "image-version").unlink()

    run_sfe(tmp_path, "", "example-org/example-repo", "1")

    # FR-101.
    assert built_versions(tmp_path) == [main_version]


def test_leaves_an_image_from_main_as_it_is(tmp_path: Path) -> None:
    run_sfe(tmp_path, "", "example-org/example-repo", "1")

    # FR-101: an image built from main's commit isn't built again.
    assert built_versions(tmp_path) == []


@pytest.mark.parametrize("option", ["--factory", "--image"])
def test_leaves_the_image_as_it_is_when_the_owner_chose_the_factory_code(
    tmp_path: Path, option: str
) -> None:
    push_to_main(tmp_path)
    choice = {
        "--factory": str(tmp_path / "factory-repo"),
        "--image": "software-factory-sfe:0123456789ab",
    }[option]

    run_sfe(tmp_path, "", option, choice, "example-org/example-repo", "1")

    # FR-101.
    assert built_versions(tmp_path) == []
