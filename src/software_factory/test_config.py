import pytest
from pydantic import ValidationError

from software_factory.config import FactoryConfig, StatusKey

STATUS = {"name": "In review", "color": "BLUE", "description": "Ready."}
SETTINGS = {
    "turn_budgets": {
        "implementer": 100,
        "quality_reviewer": 100,
        "doc_reviewer": 100,
        "fact_checker": 100,
        "fix_validator": 100,
        "decision_reviewer": 100,
        "planner": 100,
        "plan_reviewer": 100,
    },
    "check_docs": {"ignore": []},
    "check_tests": {"ignore": []},
}


def test_config_without_every_status_is_refused() -> None:
    keys = [key for key in StatusKey.__value__.__args__ if key != "needs_attention"]
    config = {
        "board": {"owner": "example-org", "number": 1},
        "statuses": dict.fromkeys(keys, STATUS),
        "labels": {},
        "settings": SETTINGS,
    }

    # TD-31: the config holds each status the factory moves an issue to.
    with pytest.raises(ValidationError, match=r"no status needs_attention\."):
        FactoryConfig.model_validate(config)
