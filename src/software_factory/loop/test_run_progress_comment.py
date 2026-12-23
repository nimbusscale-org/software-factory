"""Tests of the progress comment a run keeps up to date on its issue."""

import asyncio
import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import pytest

from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.loop.conftest import (
    ISSUE_BODY,
    ISSUE_NUMBER,
    STARTED,
    DocReview,
    doc_finding,
    doc_reviewer_turn,
    doc_to_check,
    finding,
    implementer_turn,
    open_fact_check_turn,
    push_settings,
    quality_reviewer_turn,
    services,
)
from software_factory.loop.run import RunEndedError, RunRequest, run
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    Timing,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.pull_request import PullRequest
    from software_factory.loop.run import Services
    from software_factory.roles.fake_agent_sdk import RawMessage

DASH = "\u2013"
NEW_YORK = 'time_zone = "America/New_York"\n'
THE_ISSUES_WORK = "Implementer, the issue's work"
STOPPED_REASON = "`make check` printed: make: uv: No such file or directory."
RESUMED = STARTED + timedelta(days=1)
# Stops a run that waits for an update of the comment that never comes.
TEST_LIMIT_SECONDS = 60


@dataclass
class FakeClock:
    now: datetime = STARTED

    def __call__(self) -> datetime:
        return self.now

    def advance(self, minutes: int) -> None:
        self.now += timedelta(minutes=minutes)


class MovesClock(asyncio.Event):
    """An event that moves the clock on as it's set."""

    def __init__(self, clock: FakeClock, minutes: int) -> None:
        super().__init__()
        self._clock = clock
        self._minutes = minutes

    def set(self) -> None:
        self._clock.advance(self._minutes)
        super().set()


@dataclass
class ProgressGitHub(FakeGitHub):
    """A fake GitHub that keeps each comment by an ID of its own, and lets a comment be
    edited."""

    clock: FakeClock = field(default_factory=FakeClock)
    # The body of each comment, by the comment's ID.
    bodies: dict[str, str] = field(default_factory=dict)
    # Each event is set once the progress comment holds its text.
    shown: dict[str, asyncio.Event] = field(default_factory=dict)

    async def __call__(
        self, query: str, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        if "mutation UpdateComment" in query:
            comment = str(variables["id"])
            assert comment in self.bodies
            self.keep(comment, str(variables["body"]))
            return {"data": {"updateIssueComment": {"issueComment": {"id": comment}}}}
        if "mutation AddComment" in query:
            comment = f"IC_{variables['subjectId']}_{len(self.bodies) + 1}"
            self.keep(comment, str(variables["body"]))
            edge: JsonValue = {"node": {"id": comment}}
            return {"data": {"addComment": {"commentEdge": edge}}}
        if "query ReadIssue(" in query:
            # The admission phase takes 3 minutes.
            self.clock.advance(3)
        return await super().__call__(query, variables)

    def keep(self, comment: str, body: str) -> None:
        self.bodies[comment] = body
        for text, event in self.shown.items():
            if text in body and not event.is_set():
                event.set()

    def on_issue(self) -> list[str]:
        """The body of each comment on the run's issue."""
        prefix = f"IC_{self.issue(ISSUE_NUMBER).id}_"
        return [body for key, body in self.bodies.items() if key.startswith(prefix)]

    def progress(self) -> str:
        """The run's one progress comment."""
        [comment] = [body for body in self.on_issue() if "Run started " in body]
        return comment


def progress_github() -> ProgressGitHub:
    issue = FakeIssue(number=ISSUE_NUMBER, title="Add the tiles", body=ISSUE_BODY)
    return ProgressGitHub(issues=[issue])


def progress_services(
    github: ProgressGitHub, roles: ScriptedQuery, remote: Path, tmp_path: Path
) -> Services:
    """The services of a run, or of a resume of it, which share its run folder."""
    return replace(
        services(github, roles, remote, tmp_path / "copies"),
        job_list=tmp_path / "jobs.jsonl",
        progress=tmp_path / "progress.json",
        clock=github.clock,
    )


def run_to_its_end(services: Services, *, resume: bool = False) -> PullRequest:
    request = RunRequest(
        repo=REPO,
        issue_number=ISSUE_NUMBER,
        started_at=RESUMED if resume else STARTED,
        resume=resume,
    )

    async def limited() -> PullRequest:
        async with asyncio.timeout(TEST_LIMIT_SECONDS):
            return await run(request, services)

    return asyncio.run(limited())


def takes(turn: RoleTurn, clock: FakeClock, minutes: int) -> RoleTurn:
    """The turn, which takes `minutes`. Its job has started by the time it plays."""

    def play(cwd: Path) -> list[RawMessage]:
        clock.advance(minutes)
        return turn.play(cwd)

    return replace(turn, play=play)


def job_lines(comment: str) -> list[str]:
    return [line for line in comment.splitlines() if line.startswith("- **")]


def lines_of(comment: str, job: str) -> list[str]:
    return [line for line in job_lines(comment) if line.startswith(f"- **{job}:** ")]


def without_end(line: str) -> str:
    """The job's line with only its name and its times."""
    match = re.match(rf"- \*\*.+:\*\* [\d:]+ [AP]M {DASH} [\d:]+ [AP]M\. (?=\S)", line)
    assert match is not None, line
    return match.group().strip()


def passing_roles(clock: FakeClock) -> ScriptedQuery:
    """A run whose implementer takes 34 minutes, and whose round has no finding."""
    return ScriptedQuery(
        [
            takes(
                implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"), clock, 34
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )


def test_progress_comment_lists_each_job_of_a_run(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_settings(author, NEW_YORK)
    github = progress_github()
    clock = github.clock
    quality_started, doc_started = asyncio.Event(), asyncio.Event()
    quality_ended = MovesClock(clock, 13)
    # The doc reviewer ends once the comment shows that the quality reviewer has.
    quality_end_shown = MovesClock(clock, 4)
    github.shown[f"- **Quality reviewer:** 5:07 PM {DASH} 5:20 PM. 3 findings."] = (
        quality_end_shown
    )
    roles = ScriptedQuery(
        [
            takes(
                implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"), clock, 34
            ),
            quality_reviewer_turn(
                [finding("important", f"Problem {n}.") for n in range(1, 4)],
                timing=Timing(
                    started=quality_started, waits_for=doc_started, ended=quality_ended
                ),
            ),
            doc_reviewer_turn(
                DocReview(
                    findings=[doc_finding("nit", "The item is vague.")],
                    to_check=[doc_to_check("The count may be wrong.")],
                ),
                timing=Timing(started=doc_started, waits_for=quality_end_shown),
            ),
            takes(open_fact_check_turn("R1-5", "Ask the owner."), clock, 5),
            takes(implementer_turn({"RULES.md": "Rules\n"}, "Fix it"), clock, 10),
            takes(accepting_fix_validator_turn(["R1-1", "R1-2", "R1-3"]), clock, 6),
        ]
    )

    pull_request = run_to_its_end(progress_services(github, roles, remote, tmp_path))

    comment = github.progress()
    lines = job_lines(comment)
    # FR-745-2, FR-745-3, FR-745-8.
    assert lines[:4] == [
        f"- **Admission phase:** 4:30 PM {DASH} 4:33 PM. Passed.",
        f"- **{THE_ISSUES_WORK}:** 4:33 PM {DASH} 5:07 PM. Done.",
        f"- **Check step:** 5:07 PM {DASH} 5:07 PM. Passed.",
        f"- **Comment check:** 5:07 PM {DASH} 5:07 PM. Nothing flagged.",
    ]
    # FR-745-2: the two reviewers start at the same time, so either can come first.
    assert sorted(lines[4:6]) == [
        f"- **Doc reviewer:** 5:07 PM {DASH} 5:24 PM. 2 findings.",
        f"- **Quality reviewer:** 5:07 PM {DASH} 5:20 PM. 3 findings.",
    ]
    # FR-745-2: each line gives how the job ended, in words the issue leaves open.
    assert [without_end(line) for line in lines[6:]] == [
        f"- **Fact checker:** 5:24 PM {DASH} 5:29 PM.",
        f"- **Implementer, the round's findings:** 5:29 PM {DASH} 5:39 PM.",
        f"- **Check step:** 5:39 PM {DASH} 5:39 PM.",
        f"- **Fix validator:** 5:39 PM {DASH} 5:45 PM.",
    ]
    assert "Run started Nov 24, 2026, 4:30 PM EST" in comment
    # FR-745-4.
    assert pull_request.url in comment
    assert "**Now:**" not in comment


def test_progress_comment_shows_a_job_that_goes(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_settings(author, NEW_YORK)
    github = progress_github()
    # The implementer ends only once the comment shows that it goes.
    goes = asyncio.Event()
    github.shown[f"**Now:** {THE_ISSUES_WORK}, since 4:33 PM"] = goes
    roles = passing_roles(github.clock)
    roles.turns[0] = replace(roles.turns[0], timing=Timing(waits_for=goes))

    run_to_its_end(progress_services(github, roles, remote, tmp_path))

    # FR-745-1, FR-745-3.
    assert goes.is_set()


def test_progress_comment_says_why_a_run_ended_without_a_pr(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_settings(author, NEW_YORK)
    github = progress_github()
    reason = f"{STOPPED_REASON}\n\nA second paragraph."
    roles = ScriptedQuery([implementer_turn({}, "Stop", stopped=reason)])

    with pytest.raises(RunEndedError) as ended:
        run_to_its_end(progress_services(github, roles, remote, tmp_path))

    comment = github.progress()
    # FR-745-4.
    assert str(ended.value).splitlines()[0] in comment
    assert "A second paragraph." not in comment
    assert "**Now:**" not in comment
    # FR-14: the reason stays a comment of its own.
    assert len(github.on_issue()) == 2


def test_resumed_run_carries_on_its_progress_comment(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_settings(author, NEW_YORK)
    github = progress_github()
    doc_started = asyncio.Event()
    stops = passing_roles(github.clock)
    stops.turns[1:] = [
        RoleTurn(
            QUALITY_REVIEWER,
            lambda _: [result_message(is_error=True, result="API Error: 500")],
            Timing(waits_for=doc_started),
        ),
        doc_reviewer_turn(timing=Timing(started=doc_started, hangs=True)),
    ]
    with pytest.raises(RunEndedError):
        run_to_its_end(progress_services(github, stops, remote, tmp_path))
    before = github.progress()
    [doc_review] = lines_of(before, "Doc reviewer")
    # FR-745-2: a job that was going when the run stopped is marked as stopped.
    assert doc_review.endswith(" Stopped.")
    github.clock.now = RESUMED
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])

    pull_request = run_to_its_end(
        progress_services(github, roles, remote, tmp_path), resume=True
    )

    # FR-745-5: `progress` finds one progress comment, so the resume posted no other.
    comment = github.progress()
    assert "Run started Nov 24, 2026, 4:30 PM EST" in comment
    assert "Run resumed Nov 25, 2026, 4:30 PM EST" in comment
    # FR-745-5, FR-745-2: the jobs from before the resume stay as they were, and each
    # job the resume carries on has a line for when it started again.
    assert job_lines(comment)[: len(job_lines(before))] == job_lines(before)
    again = f"Nov 25, 4:30 PM {DASH} Nov 25, 4:30 PM."
    assert lines_of(comment, "Doc reviewer") == [
        doc_review,
        f"- **Doc reviewer:** {again} 0 findings.",
    ]
    assert lines_of(comment, "Quality reviewer")[1:] == [
        f"- **Quality reviewer:** {again} 0 findings."
    ]
    assert len(job_lines(comment)) == len(job_lines(before)) + 2
    # FR-745-4.
    assert pull_request.url in comment
