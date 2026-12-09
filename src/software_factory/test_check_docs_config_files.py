import asyncio
import sys
from pathlib import Path

import pytest

from software_factory.conftest import run_git

CHECK_DOCS = (
    Path(__file__).parents[2]
    / "plugins"
    / "standards"
    / "skills"
    / "standards"
    / "check_docs.py"
)

# An ID whose issue number isn't 0, which no doc defines. It's put together here, so the
# doc check doesn't read this file as citing it.
UNDEFINED_ID = "T" + "R-9-1"

# Each file the doc check reads as a source file, by its path, and its text, which cites
# UNDEFINED_ID on line 2.
FILES = {
    "Dockerfile": f"FROM python:3.12-slim\n# {UNDEFINED_ID}.\nRUN true\n",
    "tools/Dockerfile.dev": f"FROM node:24\n# {UNDEFINED_ID}.\nRUN true\n",
    ".github/workflows/checks.yml": f"name: checks\n# {UNDEFINED_ID}.\non: push\n",
    "deploy/app.yaml": f"kind: app\n# {UNDEFINED_ID}.\nreplicas: 1\n",
    "config/tiles.toml": f"[tiles]\n# {UNDEFINED_ID}.\nsize = 3\n",
    "tox.ini": f"[tox]\n# {UNDEFINED_ID}.\nenvlist = py312\n",
}


async def run_check_docs(repo: Path) -> tuple[int | None, str, str]:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        str(CHECK_DOCS),
        "docs",
        "main",
        cwd=repo,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    return process.returncode, stdout.decode(), stderr.decode()


def check_docs(repo: Path, files: dict[str, str]) -> list[str]:
    """Commits `files` to a new repo at `repo`, and runs the doc check script there."""
    (repo / "docs").mkdir()
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    run_git("init", "--quiet", cwd=repo)
    run_git("add", "--all", cwd=repo)
    run_git("commit", "--quiet", "--message", "Add the files", cwd=repo)
    returncode, stdout, stderr = asyncio.run(run_check_docs(repo))
    assert returncode == 0, stderr
    return [line for line in stdout.splitlines() if line.strip()]


@pytest.mark.parametrize("name", list(FILES))
def test_reports_an_undefined_id_cited_in_a_config_file(
    tmp_path: Path, name: str
) -> None:
    lines = check_docs(tmp_path, {name: FILES[name]})

    # FR-642-1.
    assert any(f"{name}:2 cites {UNDEFINED_ID}" in line for line in lines), lines


@pytest.mark.parametrize("name", ["Dockerfile", ".github/workflows/checks.yml"])
def test_reports_nothing_for_an_example_id_in_a_config_file(
    tmp_path: Path, name: str
) -> None:
    text = FILES[name] + "# FR-0-1.\n"

    lines = check_docs(tmp_path, {name: text})

    # FR-536-1.
    assert [line for line in lines if "FR-0-1" in line] == []
    # FR-642-1: the script read the file, since it reports the ID whose issue number
    # isn't 0.
    assert any(f"{name}:2 cites {UNDEFINED_ID}" in line for line in lines), lines
