"""Tests that a run lists in its run folder what the model calls of each job done by
code, not by an agent, used and cost."""

import json
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from claude_agent_sdk import query

from software_factory.loop.conftest import (
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import (
    ReplayTransport,
    ScriptedQuery,
    result_message,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

MODEL_CALL_LIST = "model-calls.jsonl"

TILES_FILE = "tiles.py"
TILES = """\
def deal(players):
    # Deals 7 tiles to each player.
    return {player: 7 for player in players}


def count(tiles):
    # Counts each tile once.
    return len(tiles)
"""

NO_FLAG: JsonValue = {
    "rest_of_system": {"breaks": False, "words": ""},
    "spec_items": {"breaks": False, "words": ""},
}

# What each call of the fake comment check used with each model, by the names the list
# holds.
SONNET = "claude-sonnet-5-5"
HAIKU = "claude-haiku-4-5"
CALL_USAGE: dict[str, dict[str, int | float]] = {
    SONNET: {
        "input_tokens": 1000,
        "output_tokens": 200,
        "cache_read_input_tokens": 300,
        "cache_creation_input_tokens": 40,
        "web_search_requests": 0,
        "cost_usd": 0.25,
    },
    HAIKU: {
        "input_tokens": 50,
        "output_tokens": 6,
        "cache_read_input_tokens": 0,
        "cache_creation_input_tokens": 0,
        "web_search_requests": 0,
        "cost_usd": 0.125,
    },
}
# The names Claude Code gives them in its result's `modelUsage`.
CLAUDE_CODE_NAMES = {
    "input_tokens": "inputTokens",
    "output_tokens": "outputTokens",
    "cache_read_input_tokens": "cacheReadInputTokens",
    "cache_creation_input_tokens": "cacheCreationInputTokens",
    "web_search_requests": "webSearchRequests",
    "cost_usd": "costUSD",
}


@dataclass
class CountingCommentCheck:
    """Answers each call of the comment check with no flag, and with `CALL_USAGE` as
    what the call used. Counts the calls."""

    calls: int = 0

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        self.calls += 1
        cost = sum(usage["cost_usd"] for usage in CALL_USAGE.values())
        model_usage: JsonValue = {
            model: {CLAUDE_CODE_NAMES[name]: value for name, value in usage.items()}
            for model, usage in CALL_USAGE.items()
        }
        message = result_message(
            structured_output=NO_FLAG, total_cost_usd=cost, modelUsage=model_usage
        )
        return query(
            prompt=prompt, options=options, transport=ReplayTransport([message])
        )


def listed_lines(tmp_path: Path) -> list[dict[str, JsonValue]]:
    model_call_list = tmp_path / MODEL_CALL_LIST
    if not model_call_list.exists():
        return []
    lines = [json.loads(line) for line in model_call_list.read_text().splitlines()]
    assert all(isinstance(line, dict) for line in lines)
    return lines


def test_run_lists_what_the_comment_checks_calls_used_with_each_model(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({TILES_FILE: TILES}, "Deal the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    comment_check = CountingCommentCheck()
    github = fake_github()
    run = replace(
        services(github, roles, remote, tmp_path / "home"),
        comment_check_query=comment_check,
        model_call_list=tmp_path / MODEL_CALL_LIST,
    )

    start_run(run)

    assert len(github.pull_requests) == 1
    assert comment_check.calls > 0
    # FR-591-1: one line for the comment check's job, with each model its calls used,
    # and the tokens and cost of all its calls with that model.
    [line] = listed_lines(tmp_path)
    assert line["job"] == "comment_check"
    models = line["models"]
    assert isinstance(models, dict)
    assert set(models) == {SONNET, HAIKU}
    for model, usage in CALL_USAGE.items():
        listed = models[model]
        assert isinstance(listed, dict)
        for name, value in usage.items():
            assert listed[name] == value * comment_check.calls, (model, name)
