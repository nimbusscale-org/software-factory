"""Tests of the browsers in the SFE's image, and of run-in-image, the operations
plugin's command that runs a project's end-to-end tests in that image. The tests of
run-in-image use stand-ins for docker and gh on the PATH. The container tests run in an
SFE built from the change, and skip unless FACTORY_CONTAINER_TESTS is 1 (CS-540-1)."""

import asyncio
import os
import shutil
from dataclasses import fields
from pathlib import Path

import pytest

from software_factory.role_users import RoleUsers
from software_factory.test_operations_commands import (
    CLAUDE_LOGIN,
    GITHUB_LOGIN,
    Machine,
    make_machine,
)
from software_factory.test_role_users import as_role
from software_factory.test_run_sfe_resume import run_script

ROLE_USERS = tuple(field.name.replace("_", "-") for field in fields(RoleUsers))
BROWSERS = ("chromium", "webkit")

# Makes a project that has Playwright in the image's version among its own packages, and
# starts the browser named by the script's argument from there. Any browser inside the
# image's Playwright package is left out, since a project's own package has none.
# Nothing here downloads one, so the browser has to be the image's.
START_BROWSER = """
set -e
project="$(mktemp -d)"
trap 'rm -rf "$project"' EXIT
cd "$project"
mkdir node_modules
tar --create --exclude=.local-browsers --directory "$(npm root --global)" playwright \
  | tar --extract --directory node_modules
cat > start.js <<'END'
const name = process.argv[2];
(async () => {
  const browser = await require("playwright")[name].launch();
  const page = await browser.newPage();
  await page.setContent('<div id="box" style="width: 123px">Box</div>');
  const width = await page.evaluate(
    () => document.getElementById("box").getBoundingClientRect().width
  );
  await browser.close();
  console.error(`${name} drew a box ${width} pixels wide`);
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
END
node start.js "$1"
"""


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return make_machine(tmp_path)


def test_run_in_image_runs_a_command_on_the_folder_its_called_from(
    machine: Machine,
) -> None:
    image = machine.publish("aaaaaaaaaaaa")
    (machine.docker / "exit-status").write_text("7")
    args = ["test", "FILE=e2e/two words.spec.ts", "", "--check"]

    ended = machine.call("run-in-image", "make", *args)

    # TR-790-2: the command runs in the newest published image, which holds the
    # browsers, and not on the machine.
    [container] = machine.containers()
    assert container.image == image
    assert container.entrypoint == []
    assert container.env["SFE_COMMAND"] == "make"
    assert container.command == args
    # TR-790-2: it runs as the owner's user, on the folder it's called from, which has
    # the same path in the container.
    folder = str(machine.folder / "elsewhere")
    assert container.env["SFE_UID"] == str(os.getuid())
    volumes = [arg.removeprefix("--volume=") for arg in container.args]
    assert f"{folder}:{folder}" in volumes
    assert container.workdir == folder
    # TR-790-2: whoever calls it sees how the test ended, and what it printed.
    assert ended.returncode == 7
    assert ended.stdout == "printed in the container\n"
    assert "an error in the container" in ended.stderr


def test_run_in_image_gives_no_token_and_takes_no_slot(machine: Machine) -> None:
    machine.publish("aaaaaaaaaaaa")

    ended = machine.call("run-in-image", "make", "test")

    assert ended.returncode == 0, ended.stderr
    [container] = machine.containers()
    # AD-7: a project's tests can't use the factory's access to GitHub, nor to Claude.
    assert GITHUB_LOGIN not in container.env.values()
    assert CLAUDE_LOGIN not in container.env.values()
    # FR-630-2: the container isn't an SFE, so it takes up no slot.
    assert not any("software-factory.run-folder" in label for label in container.labels)


@pytest.mark.container
@pytest.mark.browser
@pytest.mark.parametrize("browser", BROWSERS)
@pytest.mark.parametrize("role_user", ROLE_USERS)
def test_a_role_can_start_each_browser(role_user: str, browser: str) -> None:
    started = as_role(role_user, "bash", "-c", START_BROWSER, "bash", browser)

    # TR-790-1.
    assert started.exit_code == 0, started.output
    assert f"{browser} drew a box 123 pixels wide" in started.output


@pytest.mark.container
@pytest.mark.browser
@pytest.mark.parametrize("browser", BROWSERS)
def test_the_owners_user_can_start_each_browser(browser: str) -> None:
    bash = shutil.which("bash")
    assert bash is not None

    # The start script started this SFE as it starts run-in-image's container, so the
    # test has the user and the image's environment that a command there gets.
    returncode, stderr = asyncio.run(
        run_script(
            bash, ["-c", START_BROWSER, "bash", browser], dict(os.environ), Path("/")
        )
    )

    # TR-790-2: the image holds each browser and the libraries it needs, so the machine
    # needs none.
    assert returncode == 0, stderr
    assert f"{browser} drew a box 123 pixels wide" in stderr
