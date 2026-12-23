"""Tests of the SFE's start script, tools/start-sfe.sh. The container tests among them
run in an SFE built from the change, which the start script started, and skip unless
FACTORY_CONTAINER_TESTS is 1 (CS-540-1)."""

import asyncio
import grp
import os
import pwd
import secrets
import shutil
from dataclasses import fields
from pathlib import Path

import pytest

from software_factory.role_users import RoleUsers
from software_factory.test_operations_commands import CONTAINER_COMMANDS
from software_factory.test_role_users import as_role
from software_factory.test_run_sfe_resume import run_script

START_SCRIPT = Path(__file__).parents[2] / "tools" / "start-sfe.sh"
# The owner's run folder, as run-sfe.sh mounts it in the SFE.
RUN_FOLDER = Path("/home/sfe/run")
# The first of the IDs the image gives its own users.
FIRST_IMAGE_ID = 64000
ROLE_USERS = tuple(field.name.replace("_", "-") for field in fields(RoleUsers))


@pytest.mark.parametrize("sfe_uid", [None, "", "0"])
def test_refuses_to_start_without_an_owners_user_id(
    tmp_path: Path, sfe_uid: str | None
) -> None:
    # Stand-ins, so a start script that doesn't refuse changes no user of the machine
    # the test runs on, and leaves a mark.
    mark = tmp_path / "went-on"
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir()
    for name in ("usermod", "setpriv", "command"):
        (bin_folder / name).write_text(f"#!/bin/sh\necho {name} >> '{mark}'\n")
        (bin_folder / name).chmod(0o755)
    environment = {
        "PATH": f"{bin_folder}:{os.environ['PATH']}",
        "SFE_COMMAND": str(bin_folder / "command"),
    }
    if sfe_uid is not None:
        environment["SFE_UID"] = sfe_uid
    bash = shutil.which("bash")
    assert bash is not None

    returncode, stderr = asyncio.run(
        run_script(bash, [str(START_SCRIPT)], environment, tmp_path)
    )

    # TR-689-1: the image works for each user ID other than root's, and the start script
    # refuses root's and a missing one.
    assert returncode != 0
    assert "SFE_UID" in stderr
    assert not mark.exists()


@pytest.mark.container
def test_the_workflow_has_the_owners_user_id() -> None:
    owner_id = RUN_FOLDER.stat().st_uid
    written = RUN_FOLDER / f"written-{secrets.token_hex(8)}"
    written.touch()
    try:
        written_by = written.stat().st_uid
    finally:
        written.unlink()

    # TR-689-1: the image starts as root, then gives the workflow's user the owner's ID,
    # so the files a run writes belong to the owner.
    assert Path("/proc/1").stat().st_uid == 0
    assert os.getresuid() == (owner_id, owner_id, owner_id)
    assert written_by == owner_id
    assert pwd.getpwuid(owner_id).pw_name == "sfe"
    assert os.environ["HOME"] == "/home/sfe"
    # TD-32: the workflow's user is in each role's group, and not in root's.
    groups = {grp.getgrgid(group).gr_name for group in os.getgroups()}
    assert set(ROLE_USERS) <= groups
    assert "root" not in groups


@pytest.mark.container
@pytest.mark.parametrize("role_user", ROLE_USERS)
def test_a_role_users_id_is_out_of_the_owners_way(role_user: str) -> None:
    # TR-689-1: the IDs the image gives its own users are ones an owner is unlikely to
    # have.
    assert pwd.getpwnam(role_user).pw_uid >= FIRST_IMAGE_ID


@pytest.mark.container
@pytest.mark.parametrize("role_user", ROLE_USERS)
def test_a_role_cant_read_the_tokens_in_the_first_process(role_user: str) -> None:
    switched = as_role(role_user, "id", "--user", "--name")
    # Its output goes to /dev/null, so a failure puts no token in the test's output.
    read = as_role(role_user, "sh", "-c", "cat /proc/1/environ > /dev/null")

    assert switched.output.strip() == role_user
    # TD-32: the SFE's first process has the tokens in its environment. It belongs to
    # root, and no role can read it.
    assert Path("/proc/1").stat().st_uid == 0
    assert read.exit_code != 0


@pytest.mark.container
@pytest.mark.parametrize("command", CONTAINER_COMMANDS)
def test_the_start_script_runs_each_command_the_image_holds(
    tmp_path: Path, command: str
) -> None:
    # Only root can run these two, and the test runs as the workflow's user. So the
    # stand-ins change no user, and the one for setpriv runs what follows its options.
    stand_ins = {
        "usermod": "#!/bin/sh\n",
        "setpriv": '#!/bin/sh\nuntil [ "$1" = -- ]; do shift; done\nshift\n"$@"\n',
    }
    for name, text in stand_ins.items():
        (tmp_path / name).write_text(text)
        (tmp_path / name).chmod(0o755)
    environment = {
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "SFE_UID": str(os.getuid()),
        "SFE_COMMAND": f"/opt/sfe/venv/bin/{command}",
    }
    bash = shutil.which("bash")
    assert bash is not None

    returncode, stderr = asyncio.run(
        run_script(bash, [str(START_SCRIPT)], environment, Path("/factory"))
    )

    # AD-689-2: the image holds the code each command runs. With no arguments, a command
    # prints its usage, and argparse exits with 2.
    assert returncode == 2
    assert f"usage: {command}" in stderr
