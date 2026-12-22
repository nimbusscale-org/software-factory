import asyncio
import os
import sys
from typing import TYPE_CHECKING

import pytest
import yaml
from pydantic import BaseModel

from software_factory.repo_init.conftest import INIT_BRANCH, REPO_ROOT, file_on, init
from software_factory.repo_init.fake_init_github import FakeInitGitHub

if TYPE_CHECKING:
    from pathlib import Path

DELETE_BRANCHES_FILE = ".github/workflows/delete-branches.yml"
REPO = "example-org/example-repo"
ISSUE = 12
RUN_BRANCHES = ["factory/issue-12-20261129-140000", "factory/issue-12-20261130-091500"]
ACCEPTANCE_BRANCH = "acceptance/issue-12"
OTHER_BRANCHES = [
    "main",
    "issue-12-run-transcripts",
    "factory/init-20261128-174613",
    "factory/issue-1-20261129-140000",
    "factory/issue-112-20261129-140000",
    "factory/issue-123-20261129-140000",
    "acceptance/issue-1",
    "acceptance/issue-112",
    "acceptance/issue-123",
]

# What GitHub puts in place of each expression the workflow can use.
EXPRESSIONS = {
    "${{ github.token }}": "token-for-github",
    "${{ github.repository }}": REPO,
    "${{ github.event.issue.number }}": str(ISSUE),
}

# Stands in for the two `gh api` calls the issue's Design names, on the branches in the
# file BRANCHES. Like GitHub, it lists each ref that starts with what it's given, and
# fails to delete a ref that isn't there.
FAKE_GH = f"""#!{sys.executable}
import os
import sys
from pathlib import Path

branches = Path(os.environ["BRANCHES"])
refs = ["refs/heads/" + name for name in branches.read_text().split()]
git = "repos/{REPO}/git/"
if not os.environ.get("GH_TOKEN"):
    sys.exit("gh: no token")
match sys.argv[1:]:
    case ["api", "--paginate", path, "--jq", ".[].ref"] if path.startswith(
        git + "matching-refs/heads/"
    ):
        start = "refs/" + path.removeprefix(git + "matching-refs/")
        for ref in refs:
            if ref.startswith(start):
                print(ref)
    case ["api", "--method", "DELETE", path] if path.startswith(git + "refs/heads/"):
        ref = path.removeprefix(git)
        if ref not in refs:
            sys.exit("gh: Reference does not exist (HTTP 422)")
        refs.remove(ref)
        names = [ref.removeprefix("refs/heads/") for ref in refs]
        branches.write_text("\\n".join(names))
    case other:
        sys.exit(f"gh: the fake doesn't take {{other}}")
"""


class Step(BaseModel):
    run: str
    env: dict[str, str]


class Job(BaseModel):
    steps: list[Step]


class Workflow(BaseModel):
    on: dict[str, dict[str, list[str]]]
    permissions: dict[str, str]
    jobs: dict[str, Job]


def added_workflow(remote: Path) -> str:
    """The workflow file the init script adds to a project's repo."""
    init(FakeInitGitHub(), remote)
    text = file_on(remote, INIT_BRANCH, DELETE_BRANCHES_FILE)
    assert text is not None, f"The init script didn't add {DELETE_BRANCHES_FILE}."
    return text


def parsed(text: str) -> Workflow:
    data: object = yaml.safe_load(text)
    assert isinstance(data, dict)
    # PyYAML reads the bare key `on` as True.
    if True in data:
        data["on"] = data.pop(True)
    return Workflow.model_validate(data)


def filled_in(text: str) -> str:
    """The text with each expression replaced, as GitHub does before a step runs."""
    for expression, value in EXPRESSIONS.items():
        text = text.replace(expression, value)
    assert "${{" not in text
    return text


def branches_after_closing(text: str, branches: list[str], folder: Path) -> list[str]:
    """The branches left on GitHub once the workflow has run for the closed issue."""
    [job] = parsed(text).jobs.values()
    [step] = job.steps
    commands = folder / "commands"
    commands.mkdir()
    gh = commands / "gh"
    gh.write_text(FAKE_GH, encoding="utf-8")
    gh.chmod(0o755)
    on_github = folder / "branches"
    on_github.write_text("\n".join(branches), encoding="utf-8")
    path = f"{commands}{os.pathsep}{os.environ['PATH']}"
    env = {name: filled_in(value) for name, value in step.env.items()}
    environment = {**env, "BRANCHES": str(on_github), "PATH": path}

    async def run_step() -> None:
        # How GitHub Actions runs a step that names no shell.
        process = await asyncio.create_subprocess_exec(
            *("bash", "-e", "-c", filled_in(step.run)),
            cwd=folder,
            env=environment,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        output, _ = await process.communicate()
        assert process.returncode == 0, output.decode()

    asyncio.run(run_step())
    return on_github.read_text(encoding="utf-8").split()


@pytest.mark.parametrize(
    "issue_branches",
    [
        pytest.param([*RUN_BRANCHES, ACCEPTANCE_BRANCH], id="both kinds"),
        pytest.param(RUN_BRANCHES, id="run branches only"),
        pytest.param([ACCEPTANCE_BRANCH], id="acceptance branch only"),
        pytest.param([], id="no branches"),
    ],
)
def test_closing_an_issue_deletes_its_branches_and_no_others(
    issue_branches: list[str], remote: Path, tmp_path: Path
) -> None:
    text = added_workflow(remote)

    left = branches_after_closing(text, [*OTHER_BRANCHES, *issue_branches], tmp_path)

    # FR-430-1.
    assert left == OTHER_BRANCHES


def test_the_workflow_runs_when_an_issue_closes_and_can_delete_branches(
    remote: Path,
) -> None:
    workflow = parsed(added_workflow(remote))

    # FR-430-1.
    assert workflow.on == {"issues": {"types": ["closed"]}}
    # FR-430-1: GitHub refuses to delete a branch without this permission.
    assert workflow.permissions == {"contents": "write"}


def test_the_factorys_own_repo_has_the_workflow(remote: Path) -> None:
    own = REPO_ROOT / DELETE_BRANCHES_FILE

    # FR-430-1.
    assert own.is_file()
    assert own.read_text(encoding="utf-8") == added_workflow(remote)
