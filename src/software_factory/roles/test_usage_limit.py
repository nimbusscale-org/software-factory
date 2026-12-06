from claude_agent_sdk import RateLimitEvent, RateLimitInfo

from software_factory.roles.usage_limit import reached_limit


def rejected_event(*, using_overage: bool) -> RateLimitEvent:
    raw = {
        "status": "rejected",
        "resetsAt": 1796598000,
        "rateLimitType": "five_hour",
        "isUsingOverage": using_overage,
    }
    info = RateLimitInfo(
        status="rejected",
        resets_at=1796598000,
        rate_limit_type="five_hour",
        raw=raw,
    )
    return RateLimitEvent(rate_limit_info=info, uuid="event", session_id="session")


def test_session_that_goes_on_with_extra_usage_reached_no_limit() -> None:
    # Bug: a session that went on with extra usage past its plan's limit, then ended
    # on another error, was said to have ended on the usage limit.
    assert reached_limit(rejected_event(using_overage=True)) is None
    # FR-381-11.
    limit = reached_limit(rejected_event(using_overage=False))
    assert limit is not None
    assert limit.limit_type == "five_hour"
