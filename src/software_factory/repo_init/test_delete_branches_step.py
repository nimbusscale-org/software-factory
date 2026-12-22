import asyncio
import os
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest
import yaml

from software_factory.git.working_copy import run_branch_name
from software_factory.loop.acceptance import acceptance_branch_name
from software_factory.repo_init.delete_branches_workflow import DELETE_BRANCHES_WORKFLOW

if TYPE_CHECKING:
    from pathlib import Path

RUN_BRANCH = run_branch_name(12, datetime(2026, 11, 29, 14, tzinfo=UTC))
ACCEPTANCE_BRANCH = acceptance_branch_name(12)

# Stands in for gh, on a folder that holds a file at refs/heads/<name> for each branch.
# FAILING names a branch whose delete fails. When GONE is 1, that branch is gone too.
FAKE_GH = """\
#!/usr/bin/env bash
if [[ $2 == --paginate ]]; then
  start=refs/${3#repos/example-org/example-repo/git/matching-refs/}
  find refs -type f -path "$start*"
  exit
fi
ref=${4#repos/example-org/example-repo/git/}
if [[ $ref != "refs/heads/$FAILING" ]]; then
  rm "$ref"
  exit
fi
if [[ $GONE == 1 ]]; then
  rm "$ref"
fi
echo "gh: the delete failed" >&2
exit 1
"""


def run_step(folder: Path, *, failing: str = "", gone: bool = False) -> tuple[int, str]:
    """The step's exit status and output, for issue 12 with one branch of each kind."""
    for name in (RUN_BRANCH, ACCEPTANCE_BRANCH):
        ref = folder / "refs" / "heads" / name
        ref.parent.mkdir(parents=True)
        ref.touch()
    commands = folder / "commands"
    commands.mkdir()
    gh = commands / "gh"
    gh.write_text(FAKE_GH, encoding="utf-8")
    gh.chmod(0o755)
    [step] = yaml.safe_load(DELETE_BRANCHES_WORKFLOW)["jobs"]["delete-branches"][
        "steps"
    ]
    environment = {
        "PATH": f"{commands}{os.pathsep}{os.environ['PATH']}",
        "REPO": "example-org/example-repo",
        "ISSUE": "12",
        "FAILING": failing,
        "GONE": str(int(gone)),
    }

    async def run() -> tuple[int, str]:
        process = await asyncio.create_subprocess_exec(
            *("bash", "-e", "-c", step["run"]),
            cwd=folder,
            env=environment,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        output, _ = await process.communicate()
        return await process.wait(), output.decode()

    return asyncio.run(run())


def branches_left(folder: Path) -> list[str]:
    heads = folder / "refs" / "heads"
    return [str(x.relative_to(heads)) for x in heads.rglob("*") if x.is_file()]


def test_the_branches_the_factory_names_are_deleted(tmp_path: Path) -> None:
    status, output = run_step(tmp_path)

    # FR-430-1.
    assert status == 0, output
    assert branches_left(tmp_path) == []


@pytest.mark.parametrize("failing", [RUN_BRANCH, ACCEPTANCE_BRANCH])
def test_a_branch_github_deletes_first_isnt_a_failure(
    failing: str, tmp_path: Path
) -> None:
    status, output = run_step(tmp_path, failing=failing, gone=True)

    # FR-430-1: a branch that's already gone doesn't keep the other one.
    assert status == 0, output
    assert branches_left(tmp_path) == []


@pytest.mark.parametrize("failing", [RUN_BRANCH, ACCEPTANCE_BRANCH])
def test_a_branch_that_cant_be_deleted_fails_the_step_and_keeps_no_other(
    failing: str, tmp_path: Path
) -> None:
    status, output = run_step(tmp_path, failing=failing)

    # FR-430-1: one failed delete doesn't keep the issue's other branch.
    assert branches_left(tmp_path) == [failing]
    # FR-430-1: the step passes only when each of the issue's branches is gone.
    assert status == 1
    assert f"Couldn't delete {failing}." in output
