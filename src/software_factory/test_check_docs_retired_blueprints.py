import asyncio
import sys
from pathlib import Path

from software_factory.conftest import run_git

CHECK_DOCS = (
    Path(__file__).parents[2]
    / "plugins"
    / "standards"
    / "skills"
    / "standards"
    / "check_docs.py"
)

# IDs whose issue number isn't 0, which the project's spec doesn't define. They're put
# together here, so the doc check doesn't read this file as citing them.
DELETED_ITEM = "F" + "R-9-1"
DELETED_SECTION = "F" + "-SEC-9"
MISTYPED_ITEM = "F" + "R-9-2"

FILES = {
    "docs/functional-spec.md": f"""# Functional spec

## {"F" + "-SEC-1"}: Tiles

**{"F" + "R-1"}.** The game shall deal 7 tiles.
""",
    "docs/blueprints/old-tiles.md": f"""---
status: retired
retired: 2026-11-18
---

# Old tiles

The deal follows {DELETED_ITEM}.

The board follows {DELETED_SECTION}.
""",
    "docs/blueprints/new-tiles.md": f"""---
status: active
retired:
---

# New tiles

The deal follows {MISTYPED_ITEM}.
""",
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


def check_docs(repo: Path) -> list[str]:
    """Commits `FILES` to a new repo at `repo`, and runs the doc check script there."""
    for name, text in FILES.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    run_git("init", "--quiet", cwd=repo)
    run_git("add", "--all", cwd=repo)
    run_git("commit", "--quiet", "--message", "Add the docs", cwd=repo)
    returncode, stdout, stderr = asyncio.run(run_check_docs(repo))
    assert returncode == 0, stderr
    return [line for line in stdout.splitlines() if line.strip()]


def test_reports_nothing_for_undefined_ids_in_a_retired_blueprint(
    tmp_path: Path,
) -> None:
    lines = check_docs(tmp_path)

    # FR-682-1: the script still checks citations, since it reports the one in the
    # active blueprint.
    assert any(
        f"docs/blueprints/new-tiles.md:8 cites {MISTYPED_ITEM}" in line
        for line in lines
    ), lines
    # FR-682-1.
    for undefined_id in (DELETED_ITEM, DELETED_SECTION):
        assert [line for line in lines if undefined_id in line] == []
