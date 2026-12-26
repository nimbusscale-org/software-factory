"""Tests of how the progress comment names a run's jobs and says how each ended."""

from typing import TYPE_CHECKING

import pytest

from software_factory.loop.admission import RunRefusedError
from software_factory.loop.conftest import (
    doc_reviewer_turn,
    finding,
    implementer_turn,
    push_acceptance_branch,
    push_files,
    push_settings,
    quality_reviewer_turn,
)
from software_factory.loop.job_list import resumed_job_list
from software_factory.loop.progress import KeptProgress
from software_factory.loop.run import RunEndedError
from software_factory.loop.test_run_progress_comment import (
    DASH,
    ProgressGitHub,
    job_lines,
    progress_github,
    progress_services,
    run_to_its_end,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

# `make check` fails while BROKEN.md is there.
MAKEFILE = (
    "setup:\n\t@true\n\n"
    "check:\n\t@if test -f BROKEN.md; then echo 'BROKEN.md is there'; exit 1; fi\n\n"
    "test:\n\t@true\n"
)


def names_and_ends(comment: str) -> list[tuple[str, str]]:
    """Each listed job's name, and how it ended."""
    jobs = []
    for line in job_lines(comment):
        name, rest = line.removeprefix("- **").split(":** ")
        jobs.append((name, rest.split("M. ")[-1]))
    return jobs


def rejecting_fix_validator_turn(finding_id: str) -> RoleTurn:
    verdict: JsonValue = {
        "finding_id": finding_id,
        "accepted": False,
        "reason": "It's still wrong.",
    }
    result: JsonValue = {
        "status": "done",
        "reason": "Checked the answer.",
        "verdicts": [verdict],
    }
    return RoleTurn(FIX_VALIDATOR, lambda _: [result_message(structured_output=result)])


def test_progress_comment_says_how_each_job_ended(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": MAKEFILE})
    github = progress_github()
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n", "BROKEN.md": "x\n"}, "Add tiles"),
            implementer_turn({"BROKEN.md": None}, "Remove the broken file"),
            quality_reviewer_turn([finding("important", "No tiles.")]),
            doc_reviewer_turn(),
            implementer_turn({}, "Decline it", declined=[("R1-1", "It has tiles.")]),
            rejecting_fix_validator_turn("R1-1"),
            implementer_turn({"RULES.md": "Rules\n"}, "Fix it"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )

    run_to_its_end(progress_services(github, roles, remote, tmp_path))

    jobs = names_and_ends(github.progress())
    # FR-745-2.
    assert jobs[:5] == [
        ("Admission phase", "Passed."),
        ("Implementer, the issue's work", "Done."),
        ("Check step", "1 check failed."),
        ("Implementer, a failed check step", "Done."),
        ("Check step", "Passed."),
    ]
    # FR-745-2. Sorted, since either reviewer can be the first to start.
    assert sorted(jobs[5:7]) == [
        ("Doc reviewer", "0 findings."),
        ("Quality reviewer", "1 finding."),
    ]
    # FR-745-2: each check step is listed, also the one on the answer that changed no
    # file.
    assert jobs[7:] == [
        ("Implementer, the round's findings", "Done."),
        ("Check step", "Passed."),
        ("Fix validator", "0 of 1 answer accepted."),
        ("Implementer, the fix validator's and decision reviewer's findings", "Done."),
        ("Check step", "Passed."),
        ("Fix validator", "1 of 1 answer accepted."),
    ]


def stop_in_the_round(github: ProgressGitHub, remote: Path, tmp_path: Path) -> None:
    """Runs a run whose quality reviewer fails."""
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            RoleTurn(
                QUALITY_REVIEWER,
                lambda _: [result_message(is_error=True, result="API Error: 500")],
            ),
            doc_reviewer_turn(),
        ]
    )
    with pytest.raises(RunEndedError):
        run_to_its_end(progress_services(github, roles, remote, tmp_path))


def resume(github: ProgressGitHub, remote: Path, tmp_path: Path) -> None:
    reviews = [quality_reviewer_turn([])]
    recorded = resumed_job_list(tmp_path / "jobs.jsonl").recorded
    assert recorded is not None
    if (None, "doc_reviewer", 1) not in recorded.finishes:
        reviews.append(doc_reviewer_turn())
    services = progress_services(github, ScriptedQuery(reviews), remote, tmp_path)
    run_to_its_end(services, resume=True)


def test_resume_lists_no_job_again_that_the_run_finished(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": MAKEFILE})
    github = progress_github()
    stop_in_the_round(github, remote, tmp_path)
    before = job_lines(github.progress())

    resume(github, remote, tmp_path)

    after = job_lines(github.progress())
    # FR-745-5: the resumed run's comment keeps its lines, and adds one only for a job
    # that the resume runs.
    assert after[: len(before)] == before
    assert not [line for line in after[len(before) :] if "reviewer" not in line]


def test_resume_lists_a_check_the_run_stopped_in(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": MAKEFILE})
    github = progress_github()
    stop_in_the_round(github, remote, tmp_path)
    before = job_lines(github.progress())
    path = tmp_path / "jobs.jsonl"
    lines = path.read_text().splitlines(keepends=True)
    [check] = [n for n, line in enumerate(lines) if '"kind":"check_step"' in line]
    path.write_text("".join(lines[:check]))

    resume(github, remote, tmp_path)

    [first, *_] = job_lines(github.progress())[len(before) :]
    # FR-745-5.
    assert first.startswith("- **Check step:** ")


def test_job_whose_end_a_machine_stop_lost_is_marked_as_stopped(
    remote: Path, tmp_path: Path
) -> None:
    github = progress_github()
    roles = ScriptedQuery([implementer_turn({}, "Stop", stopped="No tool.")])
    with pytest.raises(RunEndedError):
        run_to_its_end(progress_services(github, roles, remote, tmp_path))
    path = tmp_path / "progress.json"
    kept = KeptProgress.model_validate_json(path.read_text())
    kept.jobs[-1].ended = kept.jobs[-1].ended_at = None
    path.write_text(kept.model_dump_json())
    again = ScriptedQuery([implementer_turn({}, "Stop", stopped="No tool.")])

    with pytest.raises(RunEndedError):
        run_to_its_end(progress_services(github, again, remote, tmp_path), resume=True)

    # FR-745-10. No end time, since nothing recorded one.
    assert f"- **Implementer, the issue's work:** 4:33 PM {DASH} Stopped." in job_lines(
        github.progress()
    )


def test_resume_goes_on_when_the_progress_cant_be_read(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": MAKEFILE})
    github = progress_github()
    stop_in_the_round(github, remote, tmp_path)
    (tmp_path / "progress.json").write_text('{"jobs": 7}\n')

    resume(github, remote, tmp_path)

    # TR-745-2.
    assert len(github.pull_requests) == 1
    comment = github.on_issue()[-1]
    # FR-745-5: the comment gives when the run resumed.
    assert "Run resumed Nov 25, 2026, 4:30 PM EST" in comment
    assert "Run started" not in comment


def test_refused_runs_last_line_is_in_the_projects_time_zone(
    author: Path, remote: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    push_settings(author, 'time_zone = "Europe/Madrid"\n')
    # The test already passes on the default branch.
    push_acceptance_branch(author, {"tests/passes.sh": "true\n"})
    github = progress_github()

    with pytest.raises(RunRefusedError):
        run_to_its_end(progress_services(github, ScriptedQuery([]), remote, tmp_path))

    # FR-745-7, FR-745-8.
    assert capsys.readouterr().out.splitlines() == [
        "4:30 PM EST: Admission phase started.",
        "10:33 PM CET: Admission phase ended. Refused the run.",
    ]
