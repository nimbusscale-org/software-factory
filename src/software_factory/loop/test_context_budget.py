"""Tests of the context budget: what a run lists in its run folder, and what the comment
on its PR says when the implementer's first start goes past it."""

import json
import re
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

import software_factory
from software_factory.loop.conftest import (
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_settings,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError
from software_factory.loop.test_continued_run import (
    FIRST_FIX,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    run_services,
)
from software_factory.loop.test_continued_run import resume as resume_run
from software_factory.loop.test_continued_run_pr_comment import listing_starts
from software_factory.loop.test_resumed_run import failed_quality_review
from software_factory.loop.test_turn_budgets import fixing_run_turns, reply
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from software_factory.github.fake_github import FakeGitHub
    from software_factory.roles.fake_agent_sdk import RawMessage, RoleTurn

FACTORY_CONFIG = Path(software_factory.__file__).parent / "factory.toml"
BUDGET = 1_000
SECTION = (
    "## Implementer's first start that used more context than the context budget\n\n"
)
TURN_BUDGET_SECTION = "## Agents that took more turns than their turn budget\n\n"
AGENT_LIST = "agents.jsonl"


@pytest.fixture(autouse=True)
def context_budget(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Gives the factory's config the context budget BUDGET."""
    text, changed = re.subn(
        r"^context_budget_tokens = .*$",
        f"context_budget_tokens = {BUDGET}",
        FACTORY_CONFIG.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert changed == 1, "factory.toml doesn't set context_budget_tokens once."
    config = tmp_path / "factory.toml"
    config.write_text(text, encoding="utf-8")
    monkeypatch.setattr("software_factory.config.CONFIG_FILE", config)


def using(turn: RoleTurn, context: int, replies: int = 1) -> RoleTurn:
    """The turn, with `replies` replies before its result whose input is `context`
    tokens each."""

    def play(cwd: Path) -> list[RawMessage]:
        sent = [reply(f"msg_{turn.role}_{context}_{n}") for n in range(replies)]
        for each in sent:
            message = each["message"]
            assert isinstance(message, dict)
            message["usage"] = {
                "input_tokens": 1,
                "cache_read_input_tokens": context - 1,
                "cache_creation_input_tokens": 0,
                "output_tokens": 1,
            }
        return sent + turn.play(cwd)

    return replace(turn, play=play)


def add_the_tiles() -> RoleTurn:
    return implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles")


def only_comment(github: FakeGitHub) -> str:
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    return comment


def section_of(comment: str) -> str:
    """The text of the context budget's section, up to the next heading."""
    [_, after] = comment.split(SECTION)
    return after.split("\n## ")[0].strip()


def test_run_folder_lists_the_context_budget_with_only_the_implementers_first_start(
    remote: Path, tmp_path: Path
) -> None:
    [start, quality, doc, resume, validator] = fixing_run_turns()
    roles = ScriptedQuery(
        [using(start, 1_500), quality, doc, using(resume, 1_200), validator]
    )
    agent_list = tmp_path / AGENT_LIST
    run_services = services(fake_github(), roles, remote, tmp_path / "home")

    start_run(replace(run_services, runner=RoleRunner(roles, agent_list)))

    entries = [json.loads(line) for line in agent_list.read_text().splitlines()]
    [first, *later] = [e for e in entries if e["agent"] == IMPLEMENTER.name]
    # FR-806-3.
    assert first["context_budget"] == BUDGET
    assert [e["context_budget"] for e in entries if e != first] == [None] * 4
    # FR-806-2: a resume's line has the context of that resume, not of its session.
    assert first["context_used"] == 1_500
    assert [e["context_used"] for e in later] == [1_200]


def test_pr_comment_says_the_implementers_first_start_went_past_the_context_budget(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [using(add_the_tiles(), 1_001), quality_reviewer_turn([]), doc_reviewer_turn()]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    comment = only_comment(github)
    # FR-806-1.
    assert section_of(comment) == (
        "- The implementer, started: 1,001 tokens of context, past the context budget"
        " of 1,000."
    )
    assert comment.index(TURN_BUDGET_SECTION) < comment.index(SECTION)


def test_pr_comment_says_none_when_only_other_starts_went_past_the_context_budget(
    remote: Path, tmp_path: Path
) -> None:
    [start, quality, doc, resume, validator] = fixing_run_turns()
    roles = ScriptedQuery(
        [
            using(start, BUDGET),
            using(quality, 5_000),
            doc,
            using(resume, 6_000),
            validator,
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-806-1: the first start used as much as the context budget, not more.
    assert section_of(only_comment(github)) == "None."


def stop_in_the_quality_review(
    github: FakeGitHub, remote: Path, tmp_path: Path
) -> None:
    """Runs a run whose implementer's first start goes past the context budget and
    takes 5 turns, and which then ends in its quality review."""
    roles = ScriptedQuery(
        [
            using(add_the_tiles(), 1_500, replies=5),
            doc_reviewer_turn(),
            failed_quality_review(),
        ]
    )
    stopped = run_services(github, roles, remote, tmp_path)
    with pytest.raises(RunEndedError):
        start_run(listing_starts(stopped, roles, tmp_path))


def finish_the_stopped_run(github: FakeGitHub, remote: Path, tmp_path: Path) -> str:
    """Resumes the run, and hands back the comment on its PR."""
    # The doc reviewer's job may have been stopped before its finish.
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])
    resumed = run_services(github, roles, remote, tmp_path)
    resume_run(listing_starts(resumed, roles, tmp_path))
    return only_comment(github)


def test_resumed_runs_pr_comment_covers_the_first_start_before_the_resume(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    stop_in_the_quality_review(github, remote, tmp_path)

    comment = finish_the_stopped_run(github, remote, tmp_path)

    # FR-806-1.
    assert "1,500 tokens of context" in section_of(comment)


def test_resumed_run_reads_an_agent_list_written_without_the_context(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_settings(author, "[turn_budgets]\nimplementer = 4\n")
    github = fake_github()
    stop_in_the_quality_review(github, remote, tmp_path)
    agent_list = tmp_path / AGENT_LIST
    entries = [json.loads(line) for line in agent_list.read_text().splitlines()]
    for entry in entries:
        del entry["context_used"], entry["context_budget"]
    agent_list.write_text("".join(f"{json.dumps(entry)}\n" for entry in entries))

    comment = finish_the_stopped_run(github, remote, tmp_path)

    # FR-528-3: the line still reads, so the comment lists the start's turns.
    assert "The implementer, started: 5 turns, past its turn budget of 4." in comment
    # FR-806-1: the line doesn't say what context the start used.
    assert section_of(comment) == "None."


def test_continuations_pr_comment_has_no_context_budget_section(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    whole_run = ScriptedQuery(
        [using(add_the_tiles(), 1_500), quality_reviewer_turn([]), doc_reviewer_turn()]
    )
    ran = run_services(github, whole_run, remote, tmp_path)
    start_run(listing_starts(ran, whole_run, tmp_path))
    ask_for_a_fix(tmp_path, FIRST_FIX)
    answer = using(answer_turn({"TILES.md": "7 tiles\n"}), 2_000)
    roles = accepted_answer(answer)

    continued = run_services(github, roles, remote, tmp_path)
    resume_run(listing_starts(continued, roles, tmp_path))

    [opened] = github.pull_requests
    [run_comment, continuation_comment] = github.comments[opened.id]
    # FR-806-1: only the comment on the issue's work says it.
    assert SECTION in run_comment
    assert TURN_BUDGET_SECTION in continuation_comment
    assert "context budget" not in continuation_comment
