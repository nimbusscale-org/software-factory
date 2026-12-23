"""Tests of the commands in the operations plugin's bin folder, with stand-ins for
docker and gh on the PATH, an installed copy of the plugin, and no checkout of the
factory's repo."""

import asyncio
import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from software_factory.git.command import REPO_ENV_VARS

REPO_ROOT = Path(__file__).parents[2]
PUBLISHED_IMAGE = "ghcr.io/nimbusscale-org/software-factory-sfe:latest"
REPO = "example-org/example-repo"
GITHUB_LOGIN = "login-for-github"
CLAUDE_LOGIN = "login-for-claude"
CONTAINER_COMMANDS = (
    "wait-for-merge",
    "init-repo",
    "update-issue-status",
    "add-issue-label",
)
ENDS_WITHIN = 60.0

# The folder DOCKER_FOLDER names holds a folder for each image, with its files, and
# names.json, which gives the image ID each name has. The file `published` holds the ID
# of the image that the registry has under PUBLISHED_IMAGE, and a pull fails without it.
# A line of the file `calls` holds each call's arguments, and for `docker run` what the
# container gets too.
#
# A test makes these files to change what a call does:
#   exit-status  the container's exit status, else 0
#   hang         the container runs until it's stopped, and then makes `stopped`. As in
#                Docker, a signal does nothing to a container with no --init.
#   slow-copy    `docker cp` waits between the first file and the others
#   cp-fails     one `docker cp` fails after its first file
FAKE_DOCKER = r"""#!{python}
import json, os, pathlib, shutil, signal, sys, time

args = sys.argv[1:]
folder = pathlib.Path(os.environ["DOCKER_FOLDER"])
names_file = folder / "names.json"
names = json.loads(names_file.read_text())


def record(**more):
    with open(folder / "calls", "a") as calls:
        calls.write(json.dumps({"args": args, **more}) + "\n")


def write(path, text):
    written = path.with_name(f"{path.name}-{os.getpid()}")
    written.write_text(text)
    written.rename(path)


def image_id(name):
    found = names.get(name, name)
    if not (folder / "images" / found).is_dir():
        sys.exit(f"Error: No such image: {name}")
    return found


def image_at(rest):
    for place, arg in enumerate(rest):
        if arg in names or (arg and (folder / "images" / arg).is_dir()):
            return place
    sys.exit("Error: No such image")


def options(rest, *flags):
    found = []
    for place, arg in enumerate(rest):
        if arg in flags:
            found.append(rest[place + 1])
        found += [arg.split("=", 1)[1] for flag in flags if arg.startswith(flag + "=")]
    return found


def pull(rest):
    published = folder / "published"
    if rest[-1] != os.environ["PUBLISHED_IMAGE"] or not published.exists():
        sys.exit(f"Error response from daemon: can't pull {rest[-1]}")
    write(names_file, json.dumps({**names, rest[-1]: published.read_text()}))
    print(rest[-1])


def inspect(rest):
    [text] = options(rest, "--format", "-f")
    found = image_id(rest[-1])
    entrypoint = ["bash", "/factory/tools/start-sfe.sh"]
    if "Entrypoint" in text:
        print(json.dumps(entrypoint))
    elif "Labels" in text:
        print(found[-12:])
    else:
        print(found)


def create(rest):
    container = f"c0ffee{os.getpid()}"
    (folder / container).write_text(image_id(rest[image_at(rest)]))
    print(container)


def copy(rest):
    container, path = rest[-2].split(":", 1)
    source = folder / "images" / (folder / container).read_text() / path.lstrip("/")
    target = pathlib.Path(rest[-1])
    if target.is_dir() and not path.endswith("/."):
        target /= source.name
    target.mkdir(exist_ok=True)
    files = sorted(source.iterdir(), key=lambda file: file.name != "run-sfe.sh")
    for place, file in enumerate(files):
        shutil.copy(file, target / file.name)
        if place == 0:
            (folder / "copy-started").touch()
            if (folder / "cp-fails").exists():
                (folder / "cp-fails").unlink()
                sys.exit("Error response from daemon: the copy failed")
            if (folder / "slow-copy").exists():
                time.sleep(2)


def stop(pid):
    (folder / "stopped").touch()
    os.kill(pid, signal.SIGKILL)


def on_signal(number, _):
    if "--init" in args:
        stop(os.getpid())


def run(rest):
    place = image_at(rest)
    before = rest[:place]
    env = {}
    for value in options(before, "--env", "-e"):
        name, equals, text = value.partition("=")
        if equals or name in os.environ:
            env[name] = text if equals else os.environ[name]
    record(
        env=env,
        image=image_id(rest[place]),
        workdir=(options(before, "--workdir", "-w") or [None])[0],
        labels=options(before, "--label", "-l"),
        entrypoint=options(before, "--entrypoint"),
        command=rest[place + 1 :],
    )
    stops = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
    [signal.signal(number, on_signal) for number in stops]
    print("printed in the container")
    print("an error in the container", file=sys.stderr)
    if (folder / "hang").exists():
        write(folder / "running", str(os.getpid()))
        time.sleep(40)
    status = folder / "exit-status"
    sys.exit(int(status.read_text()) if status.exists() else 0)


if args[0] == "image" and args[1] in ("pull", "inspect", "tag"):
    del args[0]
if args[0] == "run":
    run(args[1:])
record()
if args[0] == "tag":
    write(names_file, json.dumps({**names, args[2]: image_id(args[1])}))
elif args[0] in ("stop", "kill"):
    stop(int((folder / "running").read_text()))
elif args[0] in ("pull", "inspect", "create", "cp"):
    {"pull": pull, "inspect": inspect, "create": create, "cp": copy}[args[0]](args[1:])
elif args[0] not in ("ps", "rm"):
    sys.exit(f"The stand-in for docker has no {args[0]}")
"""

FAKE_GH = f"""#!/usr/bin/env bash
echo "$*" >> "$DOCKER_FOLDER/gh-calls"
if [[ "$*" != "auth token" ]]; then
  echo "The stand-in for gh has no $*" >&2
  exit 1
fi
echo {GITHUB_LOGIN}
"""


@dataclass(frozen=True)
class Ended:
    """How a command ended."""

    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class Container:
    """What a container that a command started got."""

    args: list[str]
    env: dict[str, str]
    image: str
    workdir: str | None
    labels: list[str]
    entrypoint: list[str]
    command: list[str]


@dataclass(frozen=True)
class Machine:
    """A machine that has the operations plugin, and no checkout of the factory's
    repo."""

    folder: Path

    @property
    def docker(self) -> Path:
        return self.folder / "docker"

    @property
    def plugin_bin(self) -> Path:
        return self.folder / "plugin" / "bin"

    def publish(self, version: str, scripts: dict[str, str] | None = None) -> str:
        """Makes a new image the newest published one, and hands back its ID. It holds
        `scripts` in /factory/tools, else the factory's own."""
        image = f"sha256:{version:0>64}"
        tools = self.docker / "images" / image / "factory" / "tools"
        tools.mkdir(parents=True)
        if scripts is None:
            for script in (REPO_ROOT / "tools").glob("*.sh"):
                shutil.copy(script, tools / script.name)
        for name, text in (scripts or {}).items():
            (tools / name).write_text(text)
        (self.docker / "published").write_text(image)
        return image

    def calls_of(self, command: str) -> list[str]:
        """The lines that calls of a docker command, such as pull, left."""
        calls = self.docker / "calls"
        lines = calls.read_text().splitlines() if calls.exists() else []
        return [line for line in lines if json.loads(line)["args"][0] == command]

    def containers(self) -> list[Container]:
        """What each `docker run` got, in order."""
        return [Container(**json.loads(line)) for line in self.calls_of("run")]

    def environment(self) -> dict[str, str]:
        left_out = {
            *REPO_ENV_VARS,
            "CLAUDE_CODE_OAUTH_TOKEN",
            "FACTORY_ENV_FILE",
            "FACTORY_SFES_AT_ONCE",
            "FACTORY_SLOT_HOLD_MINUTES",
            "GH_TOKEN",
            "GITHUB_TOKEN",
            "SFE_PULLED_IMAGE",
            "XDG_CACHE_HOME",
            "XDG_CONFIG_HOME",
            "XDG_DATA_HOME",
        }
        kept = {name: text for name, text in os.environ.items() if name not in left_out}
        return {
            **kept,
            "PATH": f"{self.plugin_bin}:{self.folder / 'bin'}:{os.environ['PATH']}",
            "HOME": str(self.folder / "home"),
            "DOCKER_FOLDER": str(self.docker),
            "PUBLISHED_IMAGE": PUBLISHED_IMAGE,
        }

    async def start(self, command: str, *args: str) -> asyncio.subprocess.Process:
        """Starts a command by its name, from a folder that has nothing to do with the
        factory."""
        # Only the plugin's folder, since the factory's environment has some of the
        # same names.
        program = shutil.which(command, path=str(self.plugin_bin))
        assert program is not None, f"The plugin has no command {command}"
        elsewhere = self.folder / "elsewhere"
        elsewhere.mkdir(exist_ok=True)
        return await asyncio.create_subprocess_exec(
            program,
            *args,
            env=self.environment(),
            cwd=elsewhere,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

    def call(self, command: str, *args: str) -> Ended:
        async def run() -> Ended:
            return await end_of(await self.start(command, *args))

        return asyncio.run(run())


async def end_of(process: asyncio.subprocess.Process) -> Ended:
    try:
        stdout, stderr = await asyncio.wait_for(
            process.communicate(), timeout=ENDS_WITHIN
        )
    except TimeoutError:
        process.kill()
        raise
    assert process.returncode is not None
    return Ended(process.returncode, stdout.decode(), stderr.decode())


def make_machine(folder: Path) -> Machine:
    """Makes a machine with the plugin, the machine's settings file, and no image."""
    machine = Machine(folder)
    shutil.copytree(REPO_ROOT / "plugins" / "operations", folder / "plugin")
    settings = folder / "home" / ".config" / "software-factory" / ".env"
    settings.parent.mkdir(parents=True)
    settings.write_text(f"FACTORY_CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_LOGIN}\n")
    machine.docker.mkdir()
    (machine.docker / "names.json").write_text("{}")
    (folder / "bin").mkdir()
    stand_ins = {
        "docker": FAKE_DOCKER.replace("{python}", sys.executable),
        "gh": FAKE_GH,
    }
    for name, text in stand_ins.items():
        (folder / "bin" / name).write_text(text)
        (folder / "bin" / name).chmod(0o755)
    return machine


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return make_machine(tmp_path)


@pytest.mark.parametrize("option", [None, "--review", "--plan"])
def test_run_sfe_starts_an_sfe_from_any_folder(
    machine: Machine, option: str | None
) -> None:
    image = machine.publish("aaaaaaaaaaaa")

    ended = machine.call("run-sfe", *([option] if option else []), REPO, "5")

    assert ended.returncode == 0, ended.stderr
    # FR-689-1.
    [sfe] = machine.containers()
    assert sfe.command == [REPO, "5"]
    command = f"/opt/sfe/venv/bin/{option.removeprefix('--')}" if option else None
    assert sfe.env.get("SFE_COMMAND") == command
    assert sfe.env["CLAUDE_CODE_OAUTH_TOKEN"] == CLAUDE_LOGIN
    # AD-689-2: the script starts the image it came from, and pulls no other.
    assert sfe.image == image
    assert len(machine.calls_of("pull")) == 1


@pytest.mark.parametrize("command", CONTAINER_COMMANDS)
def test_a_command_runs_in_a_container_from_any_folder(
    machine: Machine, command: str
) -> None:
    image = machine.publish("aaaaaaaaaaaa")
    args = [REPO, "two words", "", "--check"]

    ended = machine.call(command, *args)

    assert ended.returncode == 0, ended.stderr
    # FR-689-1 for the init script, and AD-689-2 for each command: the image's start
    # script runs the image's own command, as the owner, in the factory's folder.
    [container] = machine.containers()
    assert container.image == image
    assert container.command == args
    assert container.entrypoint == []
    assert container.env["SFE_COMMAND"] == f"/opt/sfe/venv/bin/{command}"
    assert container.env["SFE_UID"] == str(os.getuid())
    assert container.workdir == "/factory"
    # FR-689-1: the command has what it needs to work on GitHub as the owner, and no
    # Claude Code token.
    assert container.env["GH_TOKEN"] == GITHUB_LOGIN
    for role in ("AUTHOR", "COMMITTER"):
        assert container.env[f"GIT_{role}_NAME"] == "Test"
        assert container.env[f"GIT_{role}_EMAIL"] == "test@localhost"
    assert CLAUDE_LOGIN not in container.env.values()
    # FR-630-2: the container isn't an SFE, so it takes up no slot.
    assert not any("software-factory.run-folder" in label for label in container.labels)
