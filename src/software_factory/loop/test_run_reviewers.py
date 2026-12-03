import asyncio
import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import (
    DocReview,
    doc_finding,
    doc_question,
    doc_reviewer_turn,
    doc_to_check,
    fake_github,
    finding,
    implementer_turn,
    open_fact_check_turn,
    quality_reviewer_turn,
    services,
    start_run,
    stopped_quality_reviewer_turn,
)
from software_factory.loop.run import RunEndedError
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import RoleTurn, ScriptedQuery, Timing
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pathlib import Path

SPEC = "docs/functional-spec.md"


def test_run_that_changes_a_spec_gets_both_reviews_each_round(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal tiles.\n"}, "Deal"),
            quality_reviewer_turn(
                [finding("important", "The deal skips the last player.")]
            ),
            doc_reviewer_turn(
                DocReview(
                    findings=[doc_finding("nit", "The item doesn't say how many.")],
                    to_check=[doc_to_check("The item's source is outside the repo.")],
                    questions=[doc_question("How many tiles each player gets.")],
                )
            ),
            open_fact_check_turn("R1-3", "The comments on the issue."),
            implementer_turn(
                {SPEC: "# Functional spec\n\nDeal 7 tiles.\n"},
                "Deal to every player",
                declined=[("R1-2", "The count is in the next item.")],
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(
                DocReview(findings=[doc_finding("pre_existing", "An item has no Why.")])
            ),
        ]
    )
    github = fake_github()
    review_list = tmp_path / "reviews.jsonl"
    run_services = services(github, roles, remote, tmp_path / "home")

    start_run(replace(run_services, review_list=review_list), rounds=2)

    assert not roles.turns
    quality_prompts = roles.prompts_of(QUALITY_REVIEWER)
    doc_prompts = roles.prompts_of(DOC_REVIEWER)
    # FR-61.
    assert len(quality_prompts) == 2
    assert len(doc_prompts) == 2
    # TD-23.
    quality_copies = [o.cwd for o in roles.options_of(QUALITY_REVIEWER)]
    doc_copies = [o.cwd for o in roles.options_of(DOC_REVIEWER)]
    assert all(q != d for q, d in zip(quality_copies, doc_copies, strict=True))
    # TD-12.
    [_, answer_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert "### R1-1, an important finding" in answer_prompt
    assert "### R1-2, a nit" in answer_prompt
    # FR-23: a nit reaches the implementer with its suggested rewrite.
    assert "**Suggested rewrite:** The game shall deal 7 tiles" in answer_prompt
    # TR-21, TR-10, TR-20.
    assert "R1-1" in quality_prompts[1]
    assert "R1-2" not in quality_prompts[1]
    assert "R1-1" not in doc_prompts[1]
    assert "R1-2, a nit, declined by the implementer" in doc_prompts[1]
    assert "R1-3, a finding to check, not given to the implementer" in doc_prompts[1]
    assert "R1-4, a finding to check, not given to the implementer" in doc_prompts[1]
    entries = [json.loads(line) for line in review_list.read_text().splitlines()]
    reviews = [entry for entry in entries if "reviewer" in entry]
    # FR-63.
    assert [
        (review["round_number"], review["reviewer"], review["finding_ids"])
        for review in reviews
    ] == [
        (1, "quality reviewer", {"R1-1": "/findings/0"}),
        (
            1,
            "doc reviewer",
            {"R1-2": "/findings/0", "R1-3": "/to_check/0", "R1-4": "/questions/0"},
        ),
        (2, "quality reviewer", {}),
        (2, "doc reviewer", {"R2-1": "/findings/0"}),
    ]
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-90.
    assert "the quality reviewer and the doc reviewer, reviewed" in comment
    # FR-25, FR-62.
    assert "**R2-1**, a pre-existing finding from the doc reviewer," in comment
    # FR-30, FR-62.
    assert "**R1-3**, from the doc reviewer," in comment
    assert "What to check: The comments on the issue." in comment
    assert "**R1-4**, from the doc reviewer," in comment
    assert "How many tiles each player gets." in comment


def test_doc_reviewers_important_finding_goes_to_the_implementer(
    remote: Path, tmp_path: Path
) -> None:
    important = DocReview(findings=[doc_finding("important", "The item is vague.")])
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal tiles.\n"}, "Deal"),
            quality_reviewer_turn([finding("nit", "A name could be clearer.")]),
            doc_reviewer_turn(important),
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7.\n"}, "Say how"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"), rounds=2)

    assert not roles.turns
    [_, answer_prompt] = roles.prompts_of(IMPLEMENTER.name)
    # FR-23, FR-107.
    assert "### R1-1, a nit" in answer_prompt
    assert "### R1-2, an important finding" in answer_prompt


def test_reviewer_that_ends_the_run_stops_the_other(
    remote: Path, tmp_path: Path
) -> None:
    doc_reviewer_started = asyncio.Event()
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            stopped_quality_reviewer_turn(
                "`python -c` printed: python: command not found.",
                Timing(waits_for=doc_reviewer_started),
            ),
            # It hangs before it sends anything, so it has no result when it's stopped.
            RoleTurn(
                DOC_REVIEWER,
                lambda _: [],
                Timing(started=doc_reviewer_started, hangs=True),
            ),
        ]
    )
    github = fake_github()
    agent_list = tmp_path / "agents.jsonl"
    run_services = services(github, roles, remote, tmp_path / "home")

    with pytest.raises(RunEndedError, match="python: command not found"):
        start_run(replace(run_services, runner=RoleRunner(roles, agent_list)))

    entries = [json.loads(line) for line in agent_list.read_text().splitlines()]
    # FR-46.
    assert [(entry["agent"], entry["ended"]) for entry in entries] == [
        ("implementer", "success"),
        ("quality reviewer", "success"),
        ("doc reviewer", "stopped_by_workflow"),
    ]


def test_doc_reviewer_that_stops_ends_the_run(remote: Path, tmp_path: Path) -> None:
    stopped = DocReview(
        status="stopped",
        reason="The doc check script printed: python3: command not found.",
    )
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(stopped),
        ]
    )
    github = fake_github()

    # TR-31, FR-80.
    with pytest.raises(RunEndedError, match="The doc reviewer stopped, since it"):
        start_run(services(github, roles, remote, tmp_path / "home"))

    assert not github.pull_requests


def test_review_that_ended_is_kept_when_the_other_reviewer_ends_the_run(
    remote: Path, tmp_path: Path
) -> None:
    doc_review_ended = asyncio.Event()
    review_list = tmp_path / "reviews.jsonl"
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal tiles.\n"}, "Deal"),
            stopped_quality_reviewer_turn(
                "`python -c` printed: python: command not found.",
                Timing(waits_for=doc_review_ended),
            ),
            doc_reviewer_turn(
                DocReview(findings=[doc_finding("nit", "The item is vague.")]),
                timing=Timing(ended=doc_review_ended),
            ),
        ]
    )
    run_services = replace(
        services(fake_github(), roles, remote, tmp_path / "home"),
        review_list=review_list,
    )

    with pytest.raises(RunEndedError, match="python: command not found"):
        start_run(run_services)

    reviews = [json.loads(line) for line in review_list.read_text().splitlines()]
    # FR-63.
    assert [(r["round_number"], r["reviewer"], r["finding_ids"]) for r in reviews] == [
        (1, "doc reviewer", {"R1-1": "/findings/0"})
    ]
