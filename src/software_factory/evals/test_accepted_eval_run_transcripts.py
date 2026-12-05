"""Tests of where evals/accept-eval-run.sh keeps an accepted eval run's transcripts."""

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


def environment(tmp_path: Path, data_home: Path | None) -> dict[str, str]:
    # HOME is in tmp_path too, so no test writes to the real ~/.local/share.
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    values = {
        name: value for name, value in os.environ.items() if name != "XDG_DATA_HOME"
    }
    values["HOME"] = str(home)
    if data_home is not None:
        values["XDG_DATA_HOME"] = str(data_home)
    return values


def accept(scratch: Path, env: dict[str, str]) -> tuple[int, str]:
    return asyncio.run(run_accept(scratch, env))


async def run_accept(scratch: Path, env: dict[str, str]) -> tuple[int, str]:
    bash = shutil.which("bash")
    assert bash is not None
    evals = scratch.parents[1]
    process = await asyncio.create_subprocess_exec(
        bash,
        str(evals / "accept-eval-run.sh"),
        str(scratch),
        env=env,
        cwd=evals,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await process.communicate()
    assert process.returncode is not None
    return process.returncode, stderr.decode()


def test_accepted_transcripts_go_to_the_machines_data_folder(tmp_path: Path) -> None:
    scratch = scratch_eval_run(tmp_path)
    data_home = tmp_path / "data"

    returncode, stderr = accept(scratch, environment(tmp_path, data_home))

    assert returncode == 0, stderr
    kept = data_home / "software-factory" / "eval-transcripts" / START_TIME
    evals = scratch.parents[1]
    # TD-483-1.
    assert (kept / "doc-reviewer" / "s.jsonl").is_file()
    assert not (evals / "transcripts").exists()
    assert not scratch.exists()
    # TD-44.
    assert (evals / "results" / START_TIME / "summary.json").is_file()


def test_accepted_transcripts_default_to_local_share(tmp_path: Path) -> None:
    scratch = scratch_eval_run(tmp_path)

    returncode, stderr = accept(scratch, environment(tmp_path, None))

    assert returncode == 0, stderr
    share = tmp_path / "home" / ".local" / "share"
    kept = share / "software-factory" / "eval-transcripts" / START_TIME
    # TD-483-1: with no XDG_DATA_HOME, the machine's data is in ~/.local/share.
    assert (kept / "doc-reviewer" / "s.jsonl").is_file()


def test_accepted_transcripts_never_go_over_kept_ones(tmp_path: Path) -> None:
    scratch = scratch_eval_run(tmp_path)
    data_home = tmp_path / "data"
    kept = data_home / "software-factory" / "eval-transcripts" / START_TIME
    kept.mkdir(parents=True)
    (kept / "baseline.jsonl").write_text("baseline\n")

    returncode, _ = accept(scratch, environment(tmp_path, data_home))

    # TR-39: an eval run already kept under the same name stays kept.
    assert returncode != 0
    assert (kept / "baseline.jsonl").read_text() == "baseline\n"
    assert not (kept / "doc-reviewer").exists()
    assert (scratch / "transcripts" / "doc-reviewer" / "s.jsonl").is_file()
    assert not (scratch.parents[1] / "results" / START_TIME).exists()
