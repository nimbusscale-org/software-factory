"""Tests of the deploy workflow the init script adds. They run its steps as GitHub
Actions does, with fakes in place of docker and ssh."""

import asyncio
import json
import os
import re
import sys
from typing import TYPE_CHECKING

import yaml
from pydantic import BaseModel, Field

from software_factory.conftest import commit_file, run_git
from software_factory.repo_init.conftest import INIT_BRANCH, file_on, init
from software_factory.repo_init.fake_init_github import FakeInitGitHub

if TYPE_CHECKING:
    from pathlib import Path

DEPLOY_FILE = ".github/workflows/deploy.yml"
# Not `main`, so a workflow that always names `main` fails.
DEFAULT_BRANCH = "trunk"
# With capitals, which an image's name can't have.
REPO = "Example-Org/Example-Repo"
IMAGE = "ghcr.io/example-org/example-repo:latest"
WORKFLOW_LOGIN = "token-for-github"
HOST = "server.example.com"
KNOWN_HOSTS = f"{HOST} ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIhostkey"
KEY = "-----BEGIN SAMPLE KEY-----\nline one\nline two\n-----END SAMPLE KEY-----"

# What GitHub puts in place of each expression the workflow can use.
EXPRESSIONS = {
    "github.token": WORKFLOW_LOGIN,
    "github.actor": "someone",
    "github.repository": REPO,
    "github.repository_owner": "Example-Org",
    "github.event.repository.name": "Example-Repo",
    "secrets.SFE_DEPLOY_KEY": KEY,
    "vars.SFE_DEPLOY_HOST": HOST,
    "vars.SFE_DEPLOY_KNOWN_HOSTS": KNOWN_HOSTS,
}

# Stands in for docker and ssh. It adds each call to the file CALLS, and fails a call to
# ssh when SSH_FAILS is 1. For ssh, it records what the files its options name hold,
# since the workflow can delete them afterwards.
FAKE_COMMAND = f"""#!{sys.executable}
import json
import os
import sys
from pathlib import Path

name = Path(sys.argv[0]).name
args = sys.argv[1:]
call = {{"name": name, "args": args}}
if name == "ssh":
    call["stdin"] = sys.stdin.read()
    for flag, value in zip(args, args[1:]):
        if flag == "-i":
            call["key"] = Path(value).read_text()
            call["key_mode"] = Path(value).stat().st_mode & 0o777
        if flag == "-o" and value.startswith("UserKnownHostsFile="):
            call["known_hosts"] = Path(value.partition("=")[2]).read_text()
with Path(os.environ["CALLS"]).open("a") as calls:
    calls.write(json.dumps(call) + "\\n")
if name == "ssh" and os.environ["SSH_FAILS"] == "1":
    sys.exit("ssh: the deploy failed")
"""


class Step(BaseModel):
    uses: str | None = None
    run: str | None = None
    env: dict[str, str] = Field(default_factory=dict)
    # What the step gives the Action it uses.
    inputs: dict[str, str | int | bool] = Field(default_factory=dict, alias="with")
    continue_on_error: bool = Field(default=False, alias="continue-on-error")


class Job(BaseModel):
    env: dict[str, str] = Field(default_factory=dict)
    steps: list[Step]
    continue_on_error: bool = Field(default=False, alias="continue-on-error")


class Concurrency(BaseModel):
    group: str


class Workflow(BaseModel):
    on: dict[str, dict[str, list[str]]]
    permissions: dict[str, str]
    concurrency: Concurrency
    env: dict[str, str] = Field(default_factory=dict)
    jobs: dict[str, Job]

    @property
    def job(self) -> Job:
        [job] = self.jobs.values()
        return job


class Call(BaseModel):
    name: str
    args: list[str]
    stdin: str = ""
    key: str = ""
    key_mode: int | None = None
    known_hosts: str = ""


class Deploy(BaseModel):
    passed: bool
    calls: list[Call]
    output: str


def added_workflow(author: Path, remote: Path) -> Workflow:
    """The deploy workflow the init script adds to a deployed project's repo, whose
    default branch is DEFAULT_BRANCH."""
    run_git("switch", "--quiet", "--create", DEFAULT_BRANCH, cwd=author)
    commit_file(author, "Dockerfile", "FROM scratch\n")
    commit_file(author, "software-factory.toml", "deployed = true\n")
    run_git("push", "--quiet", "origin", DEFAULT_BRANCH, cwd=author)
    run_git("symbolic-ref", "HEAD", f"refs/heads/{DEFAULT_BRANCH}", cwd=remote)
    init(FakeInitGitHub(default_branch=DEFAULT_BRANCH), remote)
    text = file_on(remote, INIT_BRANCH, DEPLOY_FILE)
    assert text is not None, f"The init script didn't add {DEPLOY_FILE}."
    data: object = yaml.safe_load(text)
    assert isinstance(data, dict)
    # PyYAML reads the bare key `on` as True.
    if True in data:
        data["on"] = data.pop(True)
    return Workflow.model_validate(data)


def filled_in(text: str) -> str:
    """The text with each expression replaced, as GitHub does before a step runs."""

    def value(match: re.Match[str]) -> str:
        return EXPRESSIONS[match.group(1)]

    return re.sub(r"\$\{\{\s*(.+?)\s*\}\}", value, text)


def deploy(
    workflow: Workflow, checkout: Path, folder: Path, *, ssh_fails: bool = False
) -> Deploy:
    """Runs the workflow's `run` steps in `checkout`, up to the first that fails."""
    commands = folder / "commands"
    home = folder / "home"
    runner_temp = folder / "runner-temp"
    for each in (commands, home, runner_temp):
        each.mkdir()
    for name in ("docker", "ssh"):
        command = commands / name
        command.write_text(FAKE_COMMAND, encoding="utf-8")
        command.chmod(0o755)
    calls = folder / "calls"
    calls.touch()
    base = {
        "PATH": f"{commands}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(home),
        "RUNNER_TEMP": str(runner_temp),
        "GITHUB_WORKSPACE": str(checkout),
        "GITHUB_ACTOR": EXPRESSIONS["github.actor"],
        "GITHUB_REPOSITORY": REPO,
        "GITHUB_REPOSITORY_OWNER": EXPRESSIONS["github.repository_owner"],
        "CALLS": str(calls),
        "SSH_FAILS": str(int(ssh_fails)),
    }

    async def run_step(step: Step) -> tuple[bool, str]:
        env = {**workflow.env, **workflow.job.env, **step.env}
        # How GitHub Actions runs a step that names no shell.
        process = await asyncio.create_subprocess_exec(
            *("bash", "-e", "-c", filled_in(step.run or "")),
            cwd=checkout,
            env={**base, **{name: filled_in(value) for name, value in env.items()}},
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        output, _ = await process.communicate()
        return process.returncode == 0, output.decode()

    passed = True
    output = ""
    for step in workflow.job.steps:
        if step.run is None:
            continue
        passed, step_output = asyncio.run(run_step(step))
        output += step_output
        if not passed:
            break
    lines = calls.read_text(encoding="utf-8").splitlines()
    made = [Call.model_validate(json.loads(line)) for line in lines]
    return Deploy(passed=passed, calls=made, output=output)


def publishes_the_image(call: Call) -> bool:
    pushes = call.args[0] == "push" or "--push" in call.args
    names_it = any(arg in {IMAGE, f"--tag={IMAGE}"} for arg in call.args)
    return call.name == "docker" and pushes and names_it


def test_each_push_to_the_default_branch_deploys_its_newest_commit(
    author: Path, remote: Path
) -> None:
    workflow = added_workflow(author, remote)

    # FR-774-3.
    assert workflow.on == {"push": {"branches": [DEFAULT_BRANCH]}}
    # FR-774-3: the app that runs is the branch as it is now, not an older commit of it.
    [checkout] = [step for step in workflow.job.steps if step.uses is not None]
    assert checkout.uses is not None
    assert checkout.uses.startswith("actions/checkout@")
    assert checkout.inputs.get("ref") == DEFAULT_BRANCH
    # FR-774-3: runs that share one group can't put an older version up last.
    assert workflow.concurrency.group == "deploy"
    # FR-774-3: GitHub refuses to publish the image without the packages permission.
    assert workflow.permissions == {"contents": "read", "packages": "write"}


def test_the_workflow_publishes_the_image_then_has_the_server_run_it(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    workflow = added_workflow(author, remote)

    result = deploy(workflow, author, tmp_path)

    assert result.passed, result.output
    # FR-774-3: the image is published before the server is told to run it.
    *docker_calls, ssh = result.calls
    assert any(publishes_the_image(call) for call in docker_calls)
    # FR-774-3: the server is told which repo to deploy, and gets the token to pull
    # the image with.
    assert ssh.name == "ssh"
    destination, repo = ssh.args[-2:]
    assert destination == f"deploy@{HOST}"
    assert repo.lower() == REPO.lower()
    assert ssh.stdin.strip() == WORKFLOW_LOGIN
    # FR-774-3: ssh refuses a key that others can read.
    assert ssh.key.strip() == KEY
    assert ssh.key_mode is not None
    assert ssh.key_mode & 0o077 == 0
    # FR-774-3: the workflow checks the server's host key.
    assert ssh.known_hosts.strip() == KNOWN_HOSTS
    assert "StrictHostKeyChecking=yes" in ssh.args


def test_the_workflow_fails_when_the_server_cant_run_the_new_version(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    workflow = added_workflow(author, remote)

    result = deploy(workflow, author, tmp_path, ssh_fails=True)

    # FR-774-3: a failed deploy fails the workflow.
    assert [call.name for call in result.calls][-1:] == ["ssh"]
    assert not result.passed
    assert not workflow.job.continue_on_error
    assert not any(step.continue_on_error for step in workflow.job.steps)
