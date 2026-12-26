"""Tests of which container tests the factory's checks run on a PR. They run the scripts
of the claude-tests job on a sample repo, with a stand-in for tools/test-in-sfe.sh."""

import asyncio
import os
import re
import sys
from typing import TYPE_CHECKING

import pytest
import yaml
from pydantic import BaseModel, Field

from software_factory.conftest import commit_file, run_git
from software_factory.test_ci_merge_queue import REPO, WORKFLOW
from software_factory.test_operations_commands import Ended, end_of

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

PACKAGE = "src/software_factory"
# The files whose container tests all start a browser.
BROWSER_TEST_FILES = (
    f"{PACKAGE}/page_check/test_open_page.py",
    f"{PACKAGE}/test_check_page.py",
    f"{PACKAGE}/test_image_browsers.py",
)

# Put together here, so a search for a marker's text doesn't find this file.
MARK = "pytest" + ".mark."
BROWSER_TEST = f"""\
import pytest


@{MARK}container
@{MARK}browser
def test_example() -> None:
    assert True
"""
BROWSER_TEST_MODULE = f"""\
import pytest

pytestmark = [{MARK}container, {MARK}browser]


def test_example() -> None:
    assert True
"""
CONTAINER_TEST = f"""\
import pytest


@{MARK}container
def test_example() -> None:
    assert True
"""

MARKED_FILE = f"{PACKAGE}/loop/test_marked.py"
CONTAINER_FILE = f"{PACKAGE}/loop/test_container.py"

# Records its arguments, each ended by a null character.
FAKE_TEST_IN_SFE = """\
#!/usr/bin/env bash
if (($# > 0)); then
  printf '%s\\0' "$@" > "$RUNNER_TEMP/arguments-$$"
fi
"""


class Step(BaseModel):
    id: str = ""
    run: str = ""
    env: dict[str, str] = Field(default_factory=dict)


class Job(BaseModel):
    steps: list[Step]


class Workflow(BaseModel):
    jobs: dict[str, Job]


def claude_tests_step(*, step_id: str = "", script: str = "") -> Step:
    workflow = Workflow.model_validate(yaml.safe_load(WORKFLOW.read_text()))
    [step] = [
        step
        for step in workflow.jobs["claude-tests"].steps
        if step_id in step.id and script in step.run
    ]
    return step


def end(program: str, *args: str, cwd: Path, env: Mapping[str, str]) -> Ended:
    async def run() -> Ended:
        process = await asyncio.create_subprocess_exec(
            program,
            *args,
            cwd=cwd,
            env={**os.environ, **env},
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        return await end_of(process)

    return asyncio.run(run())


def run_step(step: Step, repo: Path, outputs: Mapping[str, str]) -> dict[str, str]:
    """Runs the step's script as GitHub Actions does, with the changes step's outputs,
    and hands back the step's own outputs."""

    def value(match: re.Match[str]) -> str:
        name = match[1]
        prefix = "steps.changes.outputs."
        if name.startswith(prefix):
            return outputs.get(name.removeprefix(prefix), "")
        return "example"

    runner = repo.parent / "runner"
    runner.mkdir(exist_ok=True)
    output_file = runner / "output"
    output_file.write_text("")
    env = {
        name: re.sub(r"\$\{\{\s*([\w.]+)\s*\}\}", value, text)
        for name, text in step.env.items()
    }
    env |= {"RUNNER_TEMP": str(runner), "GITHUB_OUTPUT": str(output_file)}
    ended = end("bash", "-e", "-c", step.run, cwd=repo, env=env)
    assert ended.returncode == 0, ended.stdout + ended.stderr
    lines = output_file.read_text().splitlines()
    return dict(line.split("=", 1) for line in lines)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repo that holds the default branch's commit, before a PR."""
    folder = tmp_path / "repo"
    files = {
        "README.md": "Example repo\n",
        "tools/test-in-sfe.sh": FAKE_TEST_IN_SFE,
        MARKED_FILE: BROWSER_TEST,
        CONTAINER_FILE: CONTAINER_TEST,
    }
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    run_git("init", "--quiet", cwd=folder)
    run_git("add", "--all", cwd=folder)
    run_git("commit", "--quiet", "--message", "Start", cwd=folder)
    return folder


def outputs_for_change(repo: Path, name: str, text: str) -> dict[str, str]:
    """What the changes step writes for a PR that changes the one file."""
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    commit_file(repo, name, text)
    return run_step(claude_tests_step(step_id="changes"), repo, {})


def collected(*args: str) -> set[str]:
    """The factory's own tests that pytest picks for the arguments."""
    ended = end(
        sys.executable,
        *("-m", "pytest", "--collect-only", "--quiet", "-p", "no:cacheprovider"),
        *("--rootdir", str(REPO), *args),
        cwd=REPO,
        env={},
    )
    # pytest exits with 5 when it picks no test.
    assert ended.returncode in {0, 5}, ended.stdout + ended.stderr
    return {line for line in ended.stdout.splitlines() if "::" in line}


def container_test_files() -> list[str]:
    # Looking for tests in just these files takes far less time than in all of src.
    return [
        str(path)
        for path in sorted((REPO / "src").rglob("test_*.py"))
        if f"{MARK}container" in path.read_text(encoding="utf-8")
    ]


def ran_in_sfe(repo: Path, outputs: Mapping[str, str]) -> set[str]:
    """The factory's own container tests that the job runs, after a changes step with
    the outputs."""
    run_step(claude_tests_step(script="test-in-sfe.sh"), repo, outputs)
    ran: set[str] = set()
    for record in (repo.parent / "runner").glob("arguments-*"):
        args = record.read_text().split("\0")[:-1]
        if args[0] == "--image":
            args = args[2:]
        assert "/factory/src" in args
        args.remove("/factory/src")
        ran |= collected(*args, *container_test_files())
    return ran


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("Dockerfile", "FROM scratch\n"),
        ("tools/build-sfe.sh", "true\n"),
        ("tools/start-sfe.sh", "true\n"),
        ("pyproject.toml", "[project]\n"),
        ("uv.lock", "version = 1\n"),
        (".python-version", "3.14\n"),
        (f"{PACKAGE}/page_check/open-page.js", "// Example\n"),
        (f"{PACKAGE}/page_check/added.py", "ADDED = 1\n"),
        (f"{PACKAGE}/factory.toml", "[page_check]\n"),
        (".github/workflows/checks.yml", "name: Checks\n"),
        pytest.param(MARKED_FILE, BROWSER_TEST + "\n# Example\n", id="marked file"),
        pytest.param(
            f"{PACKAGE}/test_added.py", BROWSER_TEST_MODULE, id="added marked file"
        ),
    ],
)
def test_a_pr_that_changes_a_file_the_browser_tests_need_affects_them(
    repo: Path, name: str, text: str
) -> None:
    outputs = outputs_for_change(repo, name, text)

    # TR-816-1.
    assert outputs["affects_run"] == "true"
    assert outputs["affects_browsers"] == "true"


@pytest.mark.parametrize(
    ("name", "text"),
    [
        (f"{PACKAGE}/loop/command.py", "CHANGED = 1\n"),
        ("tools/run-sfe.sh", "true\n"),
        ("plugins/standards/skills/standards/tests.md", "# Tests\n"),
        (".github/workflows/publish-image.yml", "name: Publish\n"),
        pytest.param(
            CONTAINER_FILE, CONTAINER_TEST + "\n# Example\n", id="container test file"
        ),
    ],
)
def test_a_pr_that_changes_no_file_the_browser_tests_need_doesnt_affect_them(
    repo: Path, name: str, text: str
) -> None:
    outputs = outputs_for_change(repo, name, text)

    # TR-816-2.
    assert outputs["affects_run"] == "true"
    assert outputs["affects_browsers"] == "false"


def test_a_pr_that_can_affect_the_browser_tests_runs_them(repo: Path) -> None:
    outputs = outputs_for_change(repo, "Dockerfile", "FROM scratch\n")

    ran = ran_in_sfe(repo, outputs)

    browser_tests = collected("-m", "browser", *container_test_files())
    # TR-816-1.
    assert browser_tests
    assert browser_tests <= ran
    # CS-540-1: the PR's other container tests run too.
    assert ran == collected("-m", "container", *container_test_files())


def test_a_pr_that_cant_affect_the_browser_tests_runs_the_other_container_tests(
    repo: Path,
) -> None:
    outputs = outputs_for_change(repo, f"{PACKAGE}/loop/command.py", "CHANGED = 1\n")

    ran = ran_in_sfe(repo, outputs)

    container_tests = collected("-m", "container", *container_test_files())
    browser_tests = collected("-m", "browser", *container_test_files())
    # CS-816-1: each container test in these files starts a browser, and only a
    # container test carries the marker.
    in_browser_files = {
        test for test in container_tests if test.split("::")[0] in BROWSER_TEST_FILES
    }
    assert in_browser_files
    assert in_browser_files <= browser_tests <= container_tests
    # TR-816-2.
    assert ran
    assert ran == container_tests - browser_tests
