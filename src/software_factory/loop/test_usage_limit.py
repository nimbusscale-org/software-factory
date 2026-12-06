"""Tests that a run that ends on the usage limit of the owner's Claude subscription says
which limit it hit and when it resets."""

import json
from dataclasses import replace
from datetime import UTC, datetime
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
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

    from software_factory.loop.run import Services
    from software_factory.roles.fake_agent_sdk import RawMessage

# 2026-12-06 23:00 UTC, as the rate limit event gives it.
RESETS_AT = 1796598000
RESETS = datetime(2026, 12, 6, 23, 0, tzinfo=UTC)
# How the reason a job aborts with writes the reset time.
RESETS_TEXT = "2026-12-06 23:00 UTC"

# Code with a comment, which the comment check checks.
TILES = "def deal(players):\n    # Deals 7 tiles to each player.\n    return 7\n"


def limit_event(limit_type: str, status: str) -> RawMessage:
    return {
        "type": "rate_limit_event",
        "rate_limit_info": {
            "status": status,
            "resetsAt": RESETS_AT,
            "rateLimitType": limit_type,
        },
        "uuid": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        "session_id": "11111111-2222-3333-4444-555555555555",
    }


def ends_on_limit(limit_type: str, status: str = "rejected") -> list[RawMessage]:
    """A session that ends with an error after a rate limit event with `status`. The
    error's own text doesn't say when the limit resets."""
    return [
        limit_event(limit_type, status),
        result_message(is_error=True, result="You've hit your limit"),
    ]


def limit_turn(role: str, limit_type: str) -> RoleTurn:
    return RoleTurn(role, lambda _: ends_on_limit(limit_type))


def comment_check_on_limit(
    *, prompt: str, options: ClaudeAgentOptions
) -> AsyncIterator[Message]:
    transport = ReplayTransport(ends_on_limit("five_hour"))
    return query(prompt=prompt, options=options, transport=transport)


def run_services(roles: ScriptedQuery, remote: Path, tmp_path: Path) -> Services:
    return replace(
        services(fake_github(), roles, remote, tmp_path / "home"),
        run_end=tmp_path / "run-end.json",
    )


def read_record(tmp_path: Path) -> dict[str, JsonValue]:
    record = json.loads((tmp_path / "run-end.json").read_text())
    assert isinstance(record, dict)
    return record


def assert_ended_on(
    error: RunEndedError, record: dict[str, JsonValue], limit_type: str
) -> None:
    # FR-381-11.
    assert limit_type in str(error)
    assert RESETS_TEXT in str(error)
    reason = record["reason"]
    assert isinstance(reason, str)
    assert limit_type in reason
    assert RESETS_TEXT in reason
    # FR-381-11, FR-429-2: the record holds the limit and its reset time as fields of
    # their own.
    assert record["usage_limit"] == limit_type
    resets_at = record["usage_limit_resets_at"]
    assert isinstance(resets_at, str)
    assert datetime.fromisoformat(resets_at) == RESETS


@pytest.mark.parametrize("limit_type", ["five_hour", "seven_day"])
def test_run_whose_implementer_hits_the_usage_limit_names_it(
    remote: Path, tmp_path: Path, limit_type: str
) -> None:
    roles = ScriptedQuery([limit_turn(IMPLEMENTER.name, limit_type)])

    with pytest.raises(RunEndedError) as ended:
        start_run(run_services(roles, remote, tmp_path))

    # FR-381-11, FR-429-2.
    assert_ended_on(ended.value, read_record(tmp_path), limit_type)


def test_run_whose_reviewer_hits_the_usage_limit_names_it(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            limit_turn(QUALITY_REVIEWER, "five_hour"),
            doc_reviewer_turn(),
        ]
    )

    with pytest.raises(RunEndedError) as ended:
        start_run(run_services(roles, remote, tmp_path))

    # FR-381-11, FR-429-2.
    assert_ended_on(ended.value, read_record(tmp_path), "five_hour")


def test_run_whose_comment_check_hits_the_usage_limit_names_it(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"tiles.py": TILES}, "Deal the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    run = replace(
        run_services(roles, remote, tmp_path),
        comment_check_query=comment_check_on_limit,
    )

    with pytest.raises(RunEndedError) as ended:
        start_run(run)

    # FR-381-11, FR-429-2.
    assert_ended_on(ended.value, read_record(tmp_path), "five_hour")


def test_run_that_ends_short_of_the_usage_limit_names_no_limit(
    remote: Path, tmp_path: Path
) -> None:
    # The limit is near, and the session ends with an error of another kind.
    warned = RoleTurn(
        IMPLEMENTER.name,
        lambda _: [
            limit_event("five_hour", "allowed_warning"),
            result_message(is_error=True, result="API Error: 500"),
        ],
    )
    roles = ScriptedQuery([warned])

    with pytest.raises(RunEndedError):
        start_run(run_services(roles, remote, tmp_path))

    record = read_record(tmp_path)
    # FR-429-2: the record names no usage limit when the run didn't end on one.
    assert record["usage_limit"] is None
    assert record["usage_limit_resets_at"] is None
