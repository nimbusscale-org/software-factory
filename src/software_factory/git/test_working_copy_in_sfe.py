"""Container tests of the working copy: they run in an SFE built from the change, as the
workflow's user, and skip unless FACTORY_CONTAINER_TESTS is 1."""

import asyncio
import os
from typing import TYPE_CHECKING

import pytest

from software_factory.git.working_copy import Remote, in_copy, working_copy
from software_factory.loop.command import factory_home
from software_factory.role_users import SFE_ROLE_USERS

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.skipif(
    os.environ.get("FACTORY_CONTAINER_TESTS") != "1",
    reason="A container test, which runs only when FACTORY_CONTAINER_TESTS is 1.",
)

RUN_BRANCH = "factory/issue-7-20261124-213000"


def test_implementers_user_makes_the_working_copy_in_the_workflows_home(
    remote: Path, tmp_path: Path
) -> None:
    path = factory_home() / "working-copies" / "test" / tmp_path.name / "work"

    async def run() -> str:
        async with working_copy(
            Remote(str(remote)), RUN_BRANCH, path, SFE_ROLE_USERS.implementer
        ) as copy:
            return await in_copy(copy, "branch", "--show-current")

    # TD-32: the run's working copy, where a run keeps it, belongs to the implementer's
    # user.
    assert asyncio.run(run()) == RUN_BRANCH
