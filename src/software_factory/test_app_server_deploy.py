"""Tests of app-server/deploy.sh, the app server's deploy command, with a stand-in for
docker on the PATH."""

import asyncio
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "app-server" / "deploy.sh"
REPO = "nimbusscale-org/example-app"
GITHUB_LOGIN = "example-login"

# Each call's arguments go on a line of the file DOCKER_CALLS names. `docker login`
# saves its token in Docker's config folder, as the real one does. The command FAILS
# names, such as pull, fails.
FAKE_DOCKER = """#!/usr/bin/env bash
echo "$*" >> "$DOCKER_CALLS"
if [[ "$1" == login ]]; then
  cat > "$DOCKER_CONFIG/config.json"
  echo "$DOCKER_CONFIG" > "$DOCKER_CALLS.config-folder"
fi
[[ "$1" != "${FAILS:-}" ]]
"""


@dataclass
class Deploy:
    exit_code: int
    docker_calls: list[str]
    config_folder: Path | None


async def run_script(environment: dict[str, str]) -> int:
    bash = shutil.which("bash")
    assert bash is not None
    process = await asyncio.create_subprocess_exec(
        bash,
        str(SCRIPT),
        env=environment,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    await process.communicate(f"{GITHUB_LOGIN}\n".encode())
    assert process.returncode is not None
    return process.returncode


def deploy(tmp_path: Path, command: str, **settings: str) -> Deploy:
    """Runs the deploy command as sshd does, with `command` as what was asked for."""
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir()
    (bin_folder / "docker").write_text(FAKE_DOCKER)
    (bin_folder / "docker").chmod(0o755)
    (tmp_path / "sites").mkdir()
    calls = tmp_path / "docker-calls"
    environment = {
        "PATH": f"{bin_folder}:{os.environ['PATH']}",
        "HOME": str(tmp_path),
        "SSH_ORIGINAL_COMMAND": command,
        "DOCKER_CALLS": str(calls),
        **settings,
    }
    exit_code = asyncio.run(run_script(environment))
    config = tmp_path / "docker-calls.config-folder"
    return Deploy(
        exit_code,
        calls.read_text().splitlines() if calls.exists() else [],
        Path(config.read_text().strip()) if config.exists() else None,
    )


def test_runs_the_newest_image_in_place_of_the_last_version(tmp_path: Path) -> None:
    result = deploy(tmp_path, REPO)

    # TR-773-1.
    assert result.exit_code == 0
    steps = [call.split()[0] for call in result.docker_calls]
    assert steps.index("pull") < steps.index("rm") < steps.index("run")
    [run] = [call for call in result.docker_calls if call.startswith("run ")]
    assert run.endswith(f"ghcr.io/{REPO}:latest")


@pytest.mark.parametrize("step", ["login", "pull", "run"])
def test_fails_when_a_step_fails(tmp_path: Path, step: str) -> None:
    result = deploy(tmp_path, REPO, FAILS=step)

    # TR-773-2.
    assert result.exit_code != 0


@pytest.mark.parametrize(
    "command",
    [
        "",
        "bash",
        "other-org/example-app",
        "nimbusscale-org/",
        "nimbusscale-org/../example-app",
        "nimbusscale-org/example-app; id",
        "nimbusscale-org/$(id)",
        "nimbusscale-org/example-app\nid",
        "nimbusscale-org/-example-app",
    ],
)
def test_refuses_anything_but_a_repo_of_the_organization(
    tmp_path: Path, command: str
) -> None:
    result = deploy(tmp_path, command)

    # TR-773-4.
    assert result.exit_code != 0
    assert result.docker_calls == []


@pytest.mark.parametrize("fails", ["", "pull"])
def test_keeps_the_token_only_until_it_ends(tmp_path: Path, fails: str) -> None:
    result = deploy(tmp_path, REPO, FAILS=fails)

    # TR-773-5.
    assert result.config_folder is not None
    assert not result.config_folder.exists()
    assert all(GITHUB_LOGIN not in call for call in result.docker_calls)
