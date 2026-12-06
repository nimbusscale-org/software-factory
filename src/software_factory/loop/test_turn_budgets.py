import json
from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    IMPLEMENTER_SESSION,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    push_settings,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import RoleTurn, ScriptedQuery
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.roles.fake_agent_sdk import RawMessage


def reply(message_id: str) -> RawMessage:
    """One reply from the implementer's model, with Claude Code's fields."""
    return {
        "type": "assistant",
        "message": {
            "model": "claude-opus-5-5",
            "id": message_id,
            "type": "message",
            "role": "assistant",
            "content": [{"type": "text", "text": "Reading the code."}],
        },
        "parent_tool_use_id": None,
        "session_id": IMPLEMENTER_SESSION,
    }


def with_replies(turn: RoleTurn, count: int, start: str) -> RoleTurn:
    """The turn, with `count` replies from its model before its result."""

    def play(cwd: Path) -> list[RawMessage]:
        replies = [reply(f"msg_{start}_{n}") for n in range(count)]
        return replies + turn.play(cwd)

    return replace(turn, play=play)


def fixing_run_turns() -> list[RoleTurn]:
    """A run whose implementer fixes one important finding, so it's started, then
    resumed, and the fix validator checks the fix."""
    return [
        implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
        quality_reviewer_turn(
            [finding("important", "The deal skips the last player.")]
        ),
        doc_reviewer_turn(),
        implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
        accepting_fix_validator_turn(["R1-1"]),
    ]


def test_each_start_gets_a_turn_cap_of_150_percent_of_its_turn_budget(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_settings(
        author,
        "[turn_budgets]\nimplementer = 7\nquality_reviewer = 9\ndoc_reviewer = 5\n",
    )
    roles = ScriptedQuery(fixing_run_turns())

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-528-1, FR-528-2: the start and the resume each get the cap, rounded down.
    assert [options.max_turns for options in roles.options_of(IMPLEMENTER.name)] == [
        10,
        10,
    ]
    assert [options.max_turns for options in roles.options_of(QUALITY_REVIEWER)] == [13]
    assert [options.max_turns for options in roles.options_of(DOC_REVIEWER)] == [7]
    # FR-528-2: the project sets no budget for the fix validator, so it gets the
    # factory's default of 100.
    assert [options.max_turns for options in roles.options_of(FIX_VALIDATOR)] == [150]


def test_run_folder_lists_each_starts_turn_budget(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_settings(
        author,
        "[turn_budgets]\nimplementer = 7\nquality_reviewer = 9\ndoc_reviewer = 5\n",
    )
    roles = ScriptedQuery(fixing_run_turns())
    agent_list = tmp_path / "agents.jsonl"
    run_services = services(fake_github(), roles, remote, tmp_path / "home")

    start_run(replace(run_services, runner=RoleRunner(roles, agent_list)))

    entries = [json.loads(line) for line in agent_list.read_text().splitlines()]
    # FR-528-4.
    assert sorted((entry["agent"], entry["turn_budget"]) for entry in entries) == [
        (DOC_REVIEWER, 5),
        (FIX_VALIDATOR, 100),
        (IMPLEMENTER.name, 7),
        (IMPLEMENTER.name, 7),
        (QUALITY_REVIEWER, 9),
    ]


def test_pr_comment_lists_each_start_past_its_turn_budget(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_settings(author, "[turn_budgets]\nimplementer = 4\n")
    [start, *others, resume, validator] = fixing_run_turns()
    roles = ScriptedQuery(
        [
            with_replies(start, 5, "start"),
            *others,
            with_replies(resume, 2, "resume"),
            validator,
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-528-3: the start took 5 turns, past its budget of 4. The resume took 2, and
    # no other start took any.
    assert "- The implementer, started: 5 turns, past its turn budget of 4." in comment
    assert comment.count("past its turn budget") == 1


def test_no_prompt_states_a_turn_budget(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    budgets = {
        "implementer": "4321",
        "quality_reviewer": "4322",
        "doc_reviewer": "4323",
        "fix_validator": "4324",
    }
    push_settings(
        author,
        "[turn_budgets]\n"
        + "".join(f"{role} = {budget}\n" for role, budget in budgets.items()),
    )
    roles = ScriptedQuery(fixing_run_turns())

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    assert not roles.turns
    # TD-528-1.
    for call in roles.calls:
        for budget in budgets.values():
            assert budget not in call.prompt
            assert budget not in str(call.options.system_prompt)
