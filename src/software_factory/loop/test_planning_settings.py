import pytest

from software_factory.config import factory_config
from software_factory.loop.settings import SettingsError, run_settings


def test_board_has_a_planning_status_between_ready_and_in_development() -> None:
    statuses = factory_config().statuses
    order = list(statuses)

    # FR-156.
    assert statuses["planning"].name == "Planning"
    assert order.index("ready") < order.index("planning")
    assert order.index("planning") < order.index("in_development")


def test_project_sets_the_planner_and_plan_reviewer_turn_caps() -> None:
    settings = run_settings("[turn_caps]\nplanner = 7\nplan_reviewer = 9\n", None)

    # FR-6.
    assert settings.turn_caps.planner == 7
    assert settings.turn_caps.plan_reviewer == 9


def test_planner_and_plan_reviewer_have_default_turn_caps() -> None:
    caps = run_settings(None, None).turn_caps

    # FR-6, FR-32: without a settings file, the factory's defaults hold.
    assert caps.planner >= 1
    assert caps.plan_reviewer >= 1


def test_turn_cap_below_1_for_the_planner_is_refused() -> None:
    # FR-26.
    with pytest.raises(
        SettingsError,
        match=r"turn_caps\.planner: Input should be greater than or equal to 1",
    ):
        run_settings("[turn_caps]\nplanner = 0\n", None)
