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

# An ID whose issue number isn't 0, which no doc defines. It's put together here, so the
# doc check doesn't read this file as citing it.
UNDEFINED_ID = "F" + "R-9-1"

SOURCE = f'''def deal() -> int:
    # FR-0-1, TR-0-2.
    return 1


SAMPLE = """
# TD-0-1.
"""

# {UNDEFINED_ID}.
'''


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
    """Runs the doc check script from the root of `repo`, against its main branch."""
    returncode, stdout, stderr = asyncio.run(run_check_docs(repo))
    assert returncode == 0, stderr
    return [line for line in stdout.splitlines() if line.strip()]


def test_reports_nothing_for_ids_with_issue_number_zero(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "tiles.py").write_text(SOURCE)
    run_git("init", "--quiet", cwd=tmp_path)
    run_git("add", "--all", cwd=tmp_path)
    run_git("commit", "--quiet", "--message", "Add the tiles", cwd=tmp_path)

    lines = check_docs(tmp_path)

    # FR-536-1.
    for example_id in ("FR-0-1", "TR-0-2", "TD-0-1"):
        assert [line for line in lines if example_id in line] == []
    # FR-536-1: the script read the file, since it reports the ID whose issue number
    # isn't 0.
    assert any(f"tiles.py:10 cites {UNDEFINED_ID}" in line for line in lines)
