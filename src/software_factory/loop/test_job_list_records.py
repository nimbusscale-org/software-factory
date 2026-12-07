"""Tests that each finish in the job list loads back to what its job handed back."""

import json
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, get_args

import pytest

from software_factory.github.fake_github import FakeGitHub, FakeIssue
from software_factory.loop.conftest import (
    ISSUE_BODY,
    ISSUE_NUMBER,
    MAKEFILE_WITH_TEST,
    DocReview,
    doc_reviewer_turn,
    doc_to_check,
    implementer_turn,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.job_list import JobKind, Jobs
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

    from pydantic import JsonValue, TypeAdapter

    from software_factory.loop.job_list import JobId
    from software_factory.roles.fake_agent_sdk import RawMessage

SPEC = "docs/functional-spec.md"
PARENT_NUMBER = 3


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_acceptance_branch(author, {"tests/needs_tiles.sh": "test -f TILES.md\n"})
    return author


def github_with_parent_issue() -> FakeGitHub:
    return FakeGitHub(
        issues=[
            FakeIssue(number=PARENT_NUMBER, title="Build the game", body="## Goal\n"),
            FakeIssue(
                number=ISSUE_NUMBER,
                title="Add the tiles",
                body=ISSUE_BODY,
                parent=PARENT_NUMBER,
            ),
        ]
    )


def settling_fact_checker_turn(finding_id: str) -> RoleTurn:
    """The fact checker marks the finding with `finding_id` important."""

    def turn(_: Path) -> list[RawMessage]:
        settled: JsonValue = {
            "finding_id": finding_id,
            "label": "F6",
            "label_reason": "The issue settles another count.",
            "mark": "important",
            "evidence": "The issue tool read #7, whose last comment says 9 tiles.",
        }
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each finding.",
            "settled": [settled],
            "still_open": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FACT_CHECKER, turn)


@dataclass
class LoadedFinishes:
    """For each job `Jobs.run` ran, what the job handed back, and what its finish in
    the job list loads back to."""

    job_list: Path
    loaded: list[tuple[object, object]] = field(default_factory=list)

    def watch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        run = Jobs.run

        async def run_and_load[T](
            jobs: Jobs,
            kind: JobKind,
            job: Callable[[JobId], Awaitable[T]],
            record: TypeAdapter[T],
        ) -> T:
            handed_back = await run(jobs, kind, job, record)
            [*_, finish] = [
                line
                for line in map(json.loads, self.job_list.read_text().splitlines())
                if line["line"] == "finish" and line["kind"] == kind
            ]
            from_list = record.validate_json(json.dumps(finish["handed_back"]))
            self.loaded.append((handed_back, from_list))
            return handed_back

        monkeypatch.setattr(Jobs, "run", run_and_load)


def test_each_finish_loads_back_to_what_its_job_handed_back(
    remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn(
                {"TILES.md": "Tiles\n", SPEC: "# Functional spec\n\nDeal 7 tiles.\n"},
                "Add the tiles",
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(
                DocReview(to_check=[doc_to_check("The count of tiles.")])
            ),
            settling_fact_checker_turn("R1-1"),
            implementer_turn({SPEC: "# Functional spec\n\nDeal 9 tiles.\n"}, "Fix"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )
    job_list = tmp_path / "jobs.jsonl"
    finishes = LoadedFinishes(job_list)
    finishes.watch(monkeypatch)

    start_run(
        replace(
            services(github_with_parent_issue(), roles, remote, tmp_path / "home"),
            job_list=job_list,
        )
    )

    lines = [json.loads(line) for line in job_list.read_text().splitlines()]
    kinds = {line["kind"] for line in lines if line["line"] == "finish"}
    # TD-381-4: the run has a job of each kind, and each one finished.
    assert kinds == set(get_args(JobKind.__value__))
    # TD-381-4: what a resumed run reads back from each finish is what its job handed
    # back.
    assert finishes.loaded
    for handed_back, from_list in finishes.loaded:
        assert from_list == handed_back
