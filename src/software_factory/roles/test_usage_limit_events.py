"""Tests of which rate limit events name the usage limit a role's session reached."""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.role_result import RoleFailedError
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

# 2026-12-06 23:00 UTC.
RESETS_AT = 1796598000


def limit_event(
    status: str, overage_status: str | None = None, limit_type: str = "five_hour"
) -> RawMessage:
    info: dict[str, JsonValue] = {
        "status": status,
        "resetsAt": RESETS_AT,
        "rateLimitType": limit_type,
    }
    if overage_status is not None:
        info["overageStatus"] = overage_status
    return {
        "type": "rate_limit_event",
        "rate_limit_info": info,
        "uuid": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        "session_id": "11111111-2222-3333-4444-555555555555",
    }


def failed_session(events: list[RawMessage]) -> RoleFailedError:
    messages = [*events, result_message(is_error=True, result="API Error: 500")]
    runner = RoleRunner(FakeQuery([messages]))
    user = FAKE_ROLE_USERS.implementer
    with pytest.raises(RoleFailedError) as failed:
        asyncio.run(runner.start(IMPLEMENTER, "Do the work.", Path("/work"), user))
    return failed.value


@pytest.mark.parametrize("overage_status", ["allowed", "allowed_warning"])
def test_limit_passed_on_extra_usage_isnt_the_reason(overage_status: str) -> None:
    error = failed_session([limit_event("rejected", overage_status)])

    # Bug: a session that went on with extra usage past the five-hour limit, and then
    # failed on an API error, was said to have ended on the usage limit.
    assert error.usage_limit is None
    assert "five_hour" not in str(error)


def test_limit_that_resets_before_the_error_isnt_the_reason() -> None:
    error = failed_session([limit_event("rejected"), limit_event("allowed")])

    # Bug: a limit that a later event said the session was within again was given as
    # the reason for an unrelated error.
    assert error.usage_limit is None


def test_limit_stays_the_reason_after_an_event_for_another_limit() -> None:
    events = [
        limit_event("rejected"),
        limit_event("allowed", limit_type="seven_day"),
    ]
    error = failed_session(events)

    # Bug: a session that reached the five-hour limit, and then got an event saying it
    # was within the seven-day limit, ended without naming the five-hour limit.
    assert error.usage_limit is not None
    assert error.usage_limit.limit_type == "five_hour"
    assert "five_hour" in str(error)
