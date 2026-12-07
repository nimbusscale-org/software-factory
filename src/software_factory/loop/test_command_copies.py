import sys
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.github.pull_request import PullRequest
from software_factory.loop import command

if TYPE_CHECKING:
    import pytest

    from software_factory.loop.run import RunRequest, Services


def test_command_keeps_the_runs_copies_in_the_folder_the_sfe_mounts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GH_TOKEN", "token-for-github")
    monkeypatch.setenv("FACTORY_VERSION", "0123456789ab")
    monkeypatch.setenv(
        "FACTORY_RUN_FOLDER", "20261124T213000Z-example-org-example-repo-7"
    )
    given: list[Services] = []

    async def run(_request: RunRequest, services: Services) -> PullRequest:
        given.append(services)
        url = "https://github.com/example-org/example-repo/pull/100"
        return PullRequest(id="PR_100", number=100, url=url)

    monkeypatch.setattr(command, "run", run)
    monkeypatch.setattr(sys, "argv", ["run", "example-org/example-repo", "7"])

    command.main()

    # TD-381-1: the copies folder is where tools/run-sfe.sh mounts it in the SFE.
    [services] = given
    assert services.copies == Path("/home/sfe/copies")
