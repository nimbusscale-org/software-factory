"""Tests of how tools/run-sfe.sh gets the image its SFE starts from, with stand-ins for
docker and gh on the PATH, and no checkout of the factory's repo."""

import asyncio
import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.git.command import REPO_ENV_VARS

TOOLS = Path(__file__).parents[2] / "tools"
REPO = "example-org/example-repo"
PUBLISHED_IMAGE = "ghcr.io/nimbusscale-org/software-factory-sfe:latest"
LOCAL_IMAGE = "software-factory-sfe"
START_SCRIPT_ENTRYPOINT = ("bash", "/factory/tools/start-sfe.sh")
# The entrypoint of an image from before the start script.
OLD_ENTRYPOINT = ("/opt/sfe/venv/bin/run",)
ENDS_WITHIN = 60.0

# The file DOCKER_STATE names holds the images on the machine by ID, their names, and
# the image that the registry has under PUBLISHED_IMAGE, or null when a pull fails.
# Each call's arguments go on a line of the file DOCKER_CALLS names, as JSON.
# `docker ps` prints nothing, since no container runs.
# Only a pull and a tag write the state, since the script calls `docker ps` while
# `docker run` goes, and a write empties the file for a moment.
FAKE_DOCKER = r"""#!{python}
import json, os, pathlib, re, sys

args = sys.argv[1:]
with open(os.environ["DOCKER_CALLS"], "a") as calls:
    calls.write(json.dumps(args) + "\n")
state_path = pathlib.Path(os.environ["DOCKER_STATE"])
state = json.loads(state_path.read_text())


def full_name(name):
    return name if ":" in name.rsplit("/", 1)[-1] else name + ":latest"


def image_id(name):
    found = name if name in state["images"] else state["names"].get(full_name(name))
    if found is None:
        sys.exit(f"Error: No such image: {name}")
    return found


def inspect(rest):
    text, names = None, []
    while rest:
        arg = rest.pop(0)
        if arg in ("--format", "-f"):
            text = rest.pop(0)
        elif arg.startswith("--format="):
            text = arg.removeprefix("--format=")
        elif not arg.startswith("-"):
            names.append(arg)
    for name in names:
        found = image_id(name)
        image = state["images"][found]
        labels = {"software-factory.version": image["version"]}
        config = {"Entrypoint": image["entrypoint"], "Labels": labels}
        if text is None:
            print(json.dumps([{"Id": found, "Config": config}]))
            continue
        values = {
            ".Id": found,
            "json.Config.Entrypoint": json.dumps(image["entrypoint"]),
            'index.Config.Labels"software-factory.version"': image["version"],
        }
        fill_in = lambda field: values[field[1].replace(" ", "")]
        print(re.sub(r"\{\{(.*?)\}\}", fill_in, text))


if args[0] == "image" and args[1] in ("pull", "tag", "inspect"):
    args = args[1:]
if args[0] == "pull":
    name = full_name(args[-1])
    if name != os.environ["PUBLISHED_IMAGE"] or state["published"] is None:
        sys.exit(f"Error response from daemon: can't pull {name}")
    state["images"][state["published"]["id"]] = state["published"]
    state["names"][name] = state["published"]["id"]
    print(name)
elif args[0] == "tag":
    state["names"][full_name(args[2])] = image_id(args[1])
elif args[0] == "inspect":
    inspect(args[1:])
elif args[0] not in ("run", "ps"):
    sys.exit(f"The stand-in for docker has no {args[0]}")
if args[0] in ("pull", "tag"): state_path.write_text(json.dumps(state))
"""

FAKE_GH = "#!/usr/bin/env bash\necho token-for-github\n"


@dataclass(frozen=True)
class Ended:
    """How a call of a script ended."""

    returncode: int
    stderr: str


@dataclass(frozen=True)
class Machine:
    """A machine that has the factory's scripts, and no checkout of its repo."""

    folder: Path

    @property
    def runs(self) -> Path:
        return self.folder / "runs"

    @property
    def tools(self) -> Path:
        return self.folder / "scripts" / "tools"

    def state(self) -> dict[str, dict[str, str]]:
        state: dict[str, dict[str, str]] = json.loads(
            (self.folder / "docker-state").read_text()
        )
        return state

    def change_state(self, key: str, value: object) -> None:
        state = {**self.state(), key: value}
        (self.folder / "docker-state").write_text(json.dumps(state))

    def publish(
        self, version: str, entrypoint: tuple[str, ...] = START_SCRIPT_ENTRYPOINT
    ) -> str:
        """Makes a new image the newest published one, and hands back its ID."""
        image = image_of(version, entrypoint)
        self.change_state("published", image)
        return str(image["id"])

    def add_image(
        self,
        name: str,
        version: str,
        entrypoint: tuple[str, ...] = START_SCRIPT_ENTRYPOINT,
    ) -> str:
        """Puts an image on the machine under a name, and hands back its ID."""
        image = image_of(version, entrypoint)
        state = self.state()
        self.change_state("images", {**state["images"], str(image["id"]): image})
        self.change_state("names", {**state["names"], name: str(image["id"])})
        return str(image["id"])

    def docker_calls(self, command: str) -> list[list[str]]:
        """The arguments of each call of a docker command, such as pull."""
        calls = self.folder / "docker-calls"
        lines = calls.read_text().splitlines() if calls.exists() else []
        found: list[list[str]] = [json.loads(line) for line in lines]
        return [call for call in found if command in call[:2]]

    def call(
        self,
        script: Path,
        *args: str,
        cwd: Path | None = None,
        settings: dict[str, str] | None = None,
    ) -> Ended:
        """Runs a script with `settings` in its environment."""
        left_out = {
            *REPO_ENV_VARS,
            "FACTORY_ENV_FILE",
            "FACTORY_SFES_AT_ONCE",
            "SFE_PULLED_IMAGE",
            "XDG_CONFIG_HOME",
        }
        environment = {
            **{
                name: value
                for name, value in os.environ.items()
                if name not in left_out
            },
            "PATH": f"{self.folder / 'bin'}:{os.environ['PATH']}",
            "HOME": str(self.folder / "home"),
            "XDG_DATA_HOME": str(self.folder / "data"),
            "DOCKER_STATE": str(self.folder / "docker-state"),
            "DOCKER_CALLS": str(self.folder / "docker-calls"),
            "PUBLISHED_IMAGE": PUBLISHED_IMAGE,
            **(settings or {}),
        }
        return asyncio.run(
            run_script([str(script), *args], environment, cwd or self.folder)
        )

    def run_sfe(self, *args: str, pulled_image: str | None = None) -> Ended:
        """Runs run-sfe.sh with a settings file that has a token and the runs folder,
        and with SFE_PULLED_IMAGE set to `pulled_image`, if given."""
        env_file = self.folder / "settings"
        env_file.write_text(
            f"FACTORY_CLAUDE_CODE_OAUTH_TOKEN=token\nFACTORY_RUNS_FOLDER={self.runs}\n"
        )
        settings = {"FACTORY_ENV_FILE": str(env_file)}
        if pulled_image is not None:
            settings["SFE_PULLED_IMAGE"] = pulled_image
        return self.call(
            self.tools / "run-sfe.sh",
            *args,
            settings=settings,
        )


def image_of(version: str, entrypoint: tuple[str, ...]) -> dict[str, str | list[str]]:
    return {
        "id": f"sha256:{version:0>64}",
        "version": version,
        "entrypoint": list(entrypoint),
    }


async def run_script(args: list[str], environment: dict[str, str], cwd: Path) -> Ended:
    bash = shutil.which("bash")
    assert bash is not None
    process = await asyncio.create_subprocess_exec(
        bash,
        *args,
        env=environment,
        cwd=cwd,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=ENDS_WITHIN)
    except TimeoutError:
        process.kill()
        raise
    assert process.returncode is not None
    return Ended(process.returncode, stderr.decode())


def make_machine(tmp_path: Path) -> Machine:
    """Makes a machine with the scripts in a folder that git doesn't know, no images,
    and no published image."""
    machine = Machine(tmp_path)
    machine.tools.mkdir(parents=True)
    for script in TOOLS.glob("*.sh"):
        shutil.copy(script, machine.tools / script.name)
    (tmp_path / "home").mkdir()
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir()
    for name, text in {
        "docker": FAKE_DOCKER.replace("{python}", sys.executable),
        "gh": FAKE_GH,
    }.items():
        (bin_folder / name).write_text(text)
        (bin_folder / name).chmod(0o755)
    (tmp_path / "docker-state").write_text(
        json.dumps({"images": {}, "names": {}, "published": None})
    )
    return machine


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return make_machine(tmp_path)


@pytest.mark.parametrize("options", [[], ["--review"], ["--plan"]])
def test_starts_the_newest_published_image(
    machine: Machine, options: list[str]
) -> None:
    machine.add_image(f"{LOCAL_IMAGE}:latest", "aaaaaaaaaaaa")
    machine.add_image(PUBLISHED_IMAGE, "bbbbbbbbbbbb")
    newest = machine.publish("cccccccccccc")

    ended = machine.run_sfe(*options, REPO, "5")

    assert ended.returncode == 0, ended.stderr
    # FR-709-1: neither the image built on the machine nor the one pulled before is
    # used.
    [run_args] = machine.docker_calls("run")
    assert run_args[run_args.index(newest) + 1 :] == [REPO, "5"]
    [run_folder] = [
        path for path in machine.runs.iterdir() if "copies" not in path.name
    ]
    run = json.loads((run_folder / "run.json").read_text())
    # FR-44, FR-92.
    assert run["factory_version"] == "cccccccccccc"
    # TR-381-6.
    assert run["image_id"] == newest


def test_each_run_uses_the_version_published_when_it_starts(machine: Machine) -> None:
    images = []
    for issue, version in (("1", "aaaaaaaaaaaa"), ("2", "bbbbbbbbbbbb")):
        images.append(machine.publish(version))
        ended = machine.run_sfe(REPO, issue)
        assert ended.returncode == 0, ended.stderr

    # FR-709-1.
    first, second = machine.docker_calls("run")
    assert images[0] in first
    assert images[1] in second
    # FR-381-8: the first run's image keeps a name once `latest` moves, so
    # `docker image prune` leaves it for a resume.
    names = machine.state()["names"]
    assert names[f"{LOCAL_IMAGE}:aaaaaaaaaaaa"] == images[0]
    assert names[f"{LOCAL_IMAGE}:bbbbbbbbbbbb"] == images[1]


def test_starts_no_sfe_when_the_pull_fails(machine: Machine) -> None:
    machine.add_image(f"{LOCAL_IMAGE}:latest", "aaaaaaaaaaaa")
    machine.add_image(PUBLISHED_IMAGE, "bbbbbbbbbbbb")

    ended = machine.run_sfe(REPO, "1")

    # FR-709-1: a run never falls back to an image that may not be the newest.
    assert len(machine.docker_calls("pull")) == 1
    assert ended.returncode != 0
    assert machine.docker_calls("run") == []
    assert "can't pull" in ended.stderr


def test_starts_the_image_that_was_already_pulled(machine: Machine) -> None:
    pulled = machine.add_image(PUBLISHED_IMAGE, "aaaaaaaaaaaa")
    machine.publish("bbbbbbbbbbbb")

    ended = machine.run_sfe(REPO, "1", pulled_image=pulled)

    assert ended.returncode == 0, ended.stderr
    # FR-709-1: the image was the newest when the run started, before the script did.
    [run_args] = machine.docker_calls("run")
    assert pulled in run_args
    assert machine.docker_calls("pull") == []
    # FR-381-8.
    assert machine.state()["names"][f"{LOCAL_IMAGE}:aaaaaaaaaaaa"] == pulled


@pytest.mark.parametrize("option", ["--factory", "--image"])
def test_the_owners_choice_of_factory_code_comes_first(
    machine: Machine, option: str
) -> None:
    checkout = machine.folder / "checkout"
    checkout.mkdir()
    run_git("init", "--quiet", cwd=checkout)
    commit_file(checkout, "README.md", "The factory.\n")
    built = machine.add_image(f"{LOCAL_IMAGE}:latest", "aaaaaaaaaaaa")
    chosen = machine.add_image(f"{LOCAL_IMAGE}:chosen", "bbbbbbbbbbbb")
    pulled = machine.add_image(PUBLISHED_IMAGE, "cccccccccccc")
    choice, image = {
        "--factory": (str(checkout), built),
        "--image": (f"{LOCAL_IMAGE}:chosen", chosen),
    }[option]

    for args in ([REPO, "1"], [option, choice, REPO, "2"]):
        ended = machine.run_sfe(*args, pulled_image=pulled)
        assert ended.returncode == 0, ended.stderr

    # FR-709-1: the image already pulled is used only when the owner chooses no factory
    # code.
    without_choice, with_choice = machine.docker_calls("run")
    assert pulled in without_choice
    assert image in with_choice
    assert machine.docker_calls("pull") == []


@pytest.mark.parametrize("already_pulled", [False, True])
def test_refuses_a_published_image_with_no_start_script(
    machine: Machine, *, already_pulled: bool
) -> None:
    pulled = None
    if already_pulled:
        pulled = machine.add_image(PUBLISHED_IMAGE, "aaaaaaaaaaaa", OLD_ENTRYPOINT)
    else:
        machine.publish("aaaaaaaaaaaa", OLD_ENTRYPOINT)

    ended = machine.run_sfe(REPO, "1", pulled_image=pulled)

    # TR-689-1: the image can't take on the owner's user ID. The machine may have no
    # checkout to build another one from, so the message doesn't say to.
    assert ended.returncode != 0
    assert machine.docker_calls("run") == []
    assert "start script" in ended.stderr
    assert "build-sfe.sh" not in ended.stderr
