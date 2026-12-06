"""Tests that what the job list's finishes hold reads back as what each job handed
back."""

import json
from dataclasses import replace
from typing import TYPE_CHECKING, get_args

import pytest
from claude_agent_sdk import query

from software_factory.loop.conftest import (
    MAKEFILE_WITH_TEST,
    DocReview,
    doc_reviewer_turn,
    doc_to_check,
    fake_github,
    finding,
    implementer_turn,
    open_fact_check_turn,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.job_list import JobKind, Jobs
from software_factory.roles.fake_agent_sdk import (
    ReplayTransport,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue, TypeAdapter

    from software_factory.loop.job_list import JobId

JOB_LIST = "jobs.jsonl"
TEST_FILE = "tests/needs_tiles.sh"
NEEDS_TILES = "test -f TILES.md || { echo 'TILES.md is missing'; exit 1; }\n"
TILES = "def deal(players):\n    # Deals 7 tiles to each player.\n    return 7\n"
ANSWERED = "def deal(players):\n    return 7\n"

# Whether a finish's `handed_back`, as JSON text, reads back as what its job handed
# back.
type ReadsBack = Callable[[str], bool]


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    push_acceptance_branch(author, {TEST_FILE: NEEDS_TILES})
    return author


def flagging_every_comment(
    *, prompt: str, options: ClaudeAgentOptions
) -> AsyncIterator[Message]:
    answer: JsonValue = {
        "rest_of_system": {"breaks": True, "words": "Deals 7 tiles."},
        "spec_items": {"breaks": False, "words": ""},
    }
    transport = ReplayTransport([result_message(structured_output=answer)])
    return query(prompt=prompt, options=options, transport=transport)


def test_each_finish_reads_back_as_what_its_job_handed_back(
    remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n", "tiles.py": TILES}, "Add"),
            implementer_turn({"tiles.py": ANSWERED}, "Answer the comment check"),
            quality_reviewer_turn([finding("important", "The deal skips a player.")]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check("The count.")])),
            open_fact_check_turn("R1-2", "The issue's comments."),
            implementer_turn({"RULES.md": "Rules\n"}, "Deal to every player"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )
    run = replace(
        services(fake_github(), roles, remote, tmp_path / "home"),
        comment_check_query=flagging_every_comment,
        job_list=tmp_path / JOB_LIST,
    )
    reads_back: dict[JobKind, list[ReadsBack]] = {}
    run_job = Jobs.run

    async def keeping_records[T](
        jobs: Jobs,
        kind: JobKind,
        job: Callable[[JobId], Awaitable[T]],
        record: TypeAdapter[T],
    ) -> T:
        handed_back = await run_job(jobs, kind, job, record)
        reads_back.setdefault(kind, []).append(
            lambda text: record.validate_json(text) == handed_back
        )
        return handed_back

    monkeypatch.setattr(Jobs, "run", keeping_records)

    start_run(run)

    finishes = [
        line
        for line in map(json.loads, (tmp_path / JOB_LIST).read_text().splitlines())
        if line["line"] == "finish"
    ]
    # TD-381-4: each kind of job the run has records a finish.
    assert {f["kind"] for f in finishes} == set(get_args(JobKind.__value__))
    for f in finishes:
        read_back = reads_back[f["kind"]][f["count"] - 1]
        # TD-381-4: a resumed run reads back from the finish what its job handed back.
        assert read_back(json.dumps(f["handed_back"])), f
