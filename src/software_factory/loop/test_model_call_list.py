import json
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import query

from software_factory.loop.conftest import (
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError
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

TILES = "def deal(players):\n    # Deals 7 tiles to each player.\n    return 7\n"
MODEL = "claude-sonnet-5-5"
INPUT_TOKENS = 1000
COST = 0.25


@dataclass
class RefusedCommentCheck:
    """Answers each call of the comment check with an answer that doesn't fit its
    schema, and with what the call used."""

    calls: int = 0

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        self.calls += 1
        model_usage: JsonValue = {
            MODEL: {
                "inputTokens": INPUT_TOKENS,
                "outputTokens": 10,
                "cacheReadInputTokens": 0,
                "cacheCreationInputTokens": 0,
                "webSearchRequests": 0,
                "costUSD": COST,
            }
        }
        message = result_message(
            structured_output={"verdict": "The comment is fine."},
            total_cost_usd=COST,
            modelUsage=model_usage,
        )
        return query(
            prompt=prompt, options=options, transport=ReplayTransport([message])
        )


def test_lists_the_calls_of_a_comment_check_that_fails(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"tiles.py": TILES}, "Deal the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    comment_check = RefusedCommentCheck()
    model_call_list = tmp_path / "model-calls.jsonl"
    run = replace(
        services(fake_github(), roles, remote, tmp_path / "home"),
        comment_check_query=comment_check,
        model_call_list=model_call_list,
    )

    with pytest.raises(RunEndedError):
        start_run(run)

    [line] = [json.loads(text) for text in model_call_list.read_text().splitlines()]
    listed = line["models"][MODEL]
    calls_listed = listed["input_tokens"] // INPUT_TOKENS
    # FR-591-1: a call that sent its result before the check failed was billed, so it
    # counts, the refused call among them.
    assert line["job"] == "comment_check"
    assert 1 <= calls_listed <= comment_check.calls
    assert listed["cost_usd"] == COST * calls_listed
    assert line["cost_usd"] == COST * calls_listed
