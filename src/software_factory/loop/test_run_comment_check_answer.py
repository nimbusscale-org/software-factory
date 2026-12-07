from dataclasses import replace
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

TILES = "def deal(players):\n    # Deals 7 tiles to each player.\n    return 7\n"
KEPT_REASON = "The comment is right as it is."


def flags_every_comment(
    *, prompt: str, options: ClaudeAgentOptions
) -> AsyncIterator[Message]:
    answer: JsonValue = {
        "rest_of_system": {"breaks": True, "words": "Deals 7 tiles"},
        "spec_items": {"breaks": False, "words": ""},
    }
    message = result_message(structured_output=answer, total_cost_usd=0.01)
    return query(prompt=prompt, options=options, transport=ReplayTransport([message]))


def test_decline_in_the_answer_to_the_comment_check_stays_out_of_the_pr(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"tiles.py": TILES}, "Deal the tiles"),
            implementer_turn(
                {}, "Keep the comment", declined=[("tiles.py:2", KEPT_REASON)]
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()
    run = replace(
        services(github, roles, remote, tmp_path / "home"),
        comment_check_query=flags_every_comment,
    )

    start_run(run)

    assert not roles.turns
    [opened] = github.pull_requests
    # Bug: a decline in the answer to the comment check reached the PR as a declined
    # finding that no review reported.
    assert KEPT_REASON not in opened.body
    assert "tiles.py:2" not in opened.body
