"""Tests of when a role's job that aborts names the usage limit its session reached."""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import RoleFailedError, RoleRunner

if TYPE_CHECKING:
    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

TURN_CAP = result_message(subtype="error_max_turns", is_error=True)


def limit_event(status: str, overage_status: str | None) -> RawMessage:
    info: dict[str, JsonValue] = {
        "status": status,
        "resetsAt": 1796598000,
        "rateLimitType": "five_hour",
    }
    if overage_status is not None:
        info["overageStatus"] = overage_status
    return {
        "type": "rate_limit_event",
        "rate_limit_info": info,
        "uuid": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        "session_id": "11111111-2222-3333-4444-555555555555",
    }


def failed_start(messages: list[RawMessage]) -> RoleFailedError:
    runner = RoleRunner(FakeQuery([messages]))
    user = FAKE_ROLE_USERS.implementer
    with pytest.raises(RoleFailedError) as failed:
        asyncio.run(runner.start(IMPLEMENTER, "Do the work.", Path("/work"), user))
    return failed.value


@pytest.mark.parametrize(
    "events",
    [
        [limit_event("rejected", "allowed")],
        [limit_event("rejected", None), limit_event("allowed", None)],
    ],
)
def test_job_that_goes_on_after_the_limit_names_no_limit(
    events: list[RawMessage],
) -> None:
    failed = failed_start([*events, TURN_CAP])

    # Bug: a session that extra usage kept going after a `rejected` rate limit event,
    # and that then reached its turn cap, was reported as ending on the usage limit.
    assert failed.usage_limit is None
    assert "five_hour" not in str(failed)


def test_job_whose_extra_usage_is_refused_too_names_the_limit() -> None:
    failed = failed_start([limit_event("rejected", "rejected"), TURN_CAP])

    # FR-381-11: a session whose extra usage is refused too has reached the limit.
    assert failed.usage_limit is not None
    assert failed.usage_limit.limit_type == "five_hour"
    assert "five_hour" in str(failed)
