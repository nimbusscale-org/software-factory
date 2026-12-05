import asyncio
from typing import TYPE_CHECKING

from software_factory.conftest import commit_file, run_git
from software_factory.evals.case import load_case
from software_factory.evals.repo import case_repo
from software_factory.evals.test_case import write_case
from software_factory.git.command import git

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

PLACE_FILES = """\
set -eu
git init -q -b main
echo 'A shop' > README.md
git add -A
git commit -q -m 'Add the shop'
git checkout -q -b total
echo 'def total(prices): return sum(prices)' > prices.py
git add -A
git commit -q -m 'Add the total'
"""


def test_building_the_repo_from_a_git_hook_leaves_the_hooks_repo_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hooks_repo = tmp_path / "hooks-repo"
    hooks_repo.mkdir()
    run_git("init", "--quiet", cwd=hooks_repo)
    before = commit_file(hooks_repo, "notes.txt", "Notes.\n")
    folder = write_case(
        tmp_path / "cases" / "total",
        {
            "case.yaml": (
                "name: total\ndescription: D.\ntier: extended\ntags: []\n"
                "default: role\n"
                "role: {name: quality-reviewer}\n"
            ),
            "place-files.sh": PLACE_FILES,
            "graders/role/01-total.md": "---\ntype: llm\n---\n\nThe total is right.\n",
        },
    )
    case = load_case(folder)
    # What git sets for a hook it starts in the hooks repo.
    monkeypatch.setenv("GIT_DIR", str(hooks_repo / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(hooks_repo / ".git" / "index"))

    async def build() -> str:
        async with case_repo(case) as repo:
            return await git("log", "--format=%s", cwd=repo.path)

    log = asyncio.run(build())

    # Bug: run from a git hook, the script's git commands changed the hook's repo,
    # set core.bare there, and made its commits and branch there.
    assert run_git("rev-parse", "HEAD", cwd=hooks_repo).strip() == before
    assert run_git("branch", "--list", "total", cwd=hooks_repo) == ""
    assert run_git("config", "--get", "core.bare", cwd=hooks_repo) == "false\n"
    assert log.split("\n") == ["Add the total", "Add the shop"]
