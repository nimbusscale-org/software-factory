import asyncio
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import query

from software_factory.conftest import commit_file, run_git
from software_factory.loop.comment_check import CommentCheckError, check_comments
from software_factory.roles.fake_agent_sdk import ReplayTransport, result_message

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

    from software_factory.roles.run import Query

PRICES = """\
def total(prices):
    # The checkout module calls this once for each cart.
    return sum(prices)
"""


def answering(answer: JsonValue) -> Query:
    def fake_query(
        *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        message = result_message(structured_output=answer, total_cost_usd=0.01)
        return query(
            prompt=prompt, options=options, transport=ReplayTransport([message])
        )

    return fake_query


def test_an_answer_that_doesnt_fit_its_schema_is_refused(tmp_path: Path) -> None:
    run_git("init", "--quiet", cwd=tmp_path)
    base = commit_file(tmp_path, "README", "A shop.\n")
    head = commit_file(tmp_path, "prices.py", PRICES)
    # Each rule's answer says it breaks, as a string where the schema has a boolean.
    answer: JsonValue = {
        "rest_of_system": {"breaks": "yes", "words": "calls this"},
        "spec_items": {"breaks": "yes", "words": ""},
    }

    with pytest.raises(CommentCheckError, match="doesn't fit") as refused:
        asyncio.run(check_comments(answering(answer), tmp_path, base, head))

    # TR-14: the comment check acts on no answer that doesn't fit its schema.
    assert "Input should be a valid boolean" in str(refused.value)
