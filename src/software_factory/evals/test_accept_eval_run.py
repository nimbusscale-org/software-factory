"""Tests of how evals/accept-eval-run.sh finds and fills the folder for a kept eval
run's transcripts."""

import asyncio
import os
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).parents[3]
START_TIME = "20261202T004022Z"


def scratch_eval_run(tmp_path: Path) -> Path:
    evals = tmp_path / "factory" / "evals"
    evals.mkdir(parents=True)
    shutil.copy(REPO_ROOT / "evals" / "accept-eval-run.sh", evals)
    scratch = evals / "scratch" / START_TIME
    (scratch / "transcripts" / "doc-reviewer").mkdir(parents=True)
    (scratch / "transcripts" / "doc-reviewer" / "s.jsonl").write_text("{}\n")
    (scratch / "summary.json").write_text("{}\n")
    return scratch


def accept(scratch: Path, home: Path, data_home: str) -> None:
    environment = os.environ | {"HOME": str(home), "XDG_DATA_HOME": data_home}
    asyncio.run(run_accept(scratch, environment))


async def run_accept(scratch: Path, environment: dict[str, str]) -> None:
    bash = shutil.which("bash")
    assert bash is not None
    evals = scratch.parents[1]
    process = await asyncio.create_subprocess_exec(
        bash,
        str(evals / "accept-eval-run.sh"),
        str(scratch),
        env=environment,
        cwd=evals,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await process.communicate()
    assert process.returncode == 0, stderr.decode()


def test_accepted_transcripts_ignore_a_relative_data_home(tmp_path: Path) -> None:
    scratch = scratch_eval_run(tmp_path)
    evals = scratch.parents[1]
    home = tmp_path / "home"

    accept(scratch, home, "data")

    share = home / ".local" / "share"
    kept = share / "software-factory" / "eval-transcripts" / START_TIME
    # TD-483-1: a relative XDG_DATA_HOME, which would be taken from the folder the
    # script runs in, gives way to ~/.local/share.
    assert (kept / "doc-reviewer" / "s.jsonl").is_file()
    assert not (evals / "data").exists()


def test_accepted_transcripts_replace_a_partial_copy(tmp_path: Path) -> None:
    scratch = scratch_eval_run(tmp_path)
    data_home = tmp_path / "data"
    kept_transcripts = data_home / "software-factory" / "eval-transcripts"
    partial = kept_transcripts / f".{START_TIME}.partial"
    (partial / "doc-reviewer").mkdir(parents=True)
    (partial / "doc-reviewer" / "cut-short.jsonl").write_text("{")

    accept(scratch, tmp_path / "home", str(data_home))

    kept = kept_transcripts / START_TIME / "doc-reviewer"
    # TR-39: a copy an earlier try left cut short doesn't stop the eval run from being
    # kept, and none of it is kept with it.
    assert sorted(p.name for p in kept.iterdir()) == ["s.jsonl"]
    assert not partial.exists()
