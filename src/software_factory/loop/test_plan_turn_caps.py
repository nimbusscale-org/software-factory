import pytest

from software_factory.loop.settings import SettingsError, run_settings


def test_project_sets_the_planner_and_plan_reviewer_turn_caps() -> None:
    settings = run_settings("[turn_caps]\nplanner = 7\nplan_reviewer = 9\n", None)

    # FR-6.
    assert settings.turn_caps.planner == 7
    assert settings.turn_caps.plan_reviewer == 9


def test_planner_and_plan_reviewer_get_the_factorys_default_turn_caps() -> None:
    caps = run_settings(None, None).turn_caps

    # FR-6: without a setting from the project, each gets the factory's default.
    assert caps.planner == 100
    assert caps.plan_reviewer == 100


def test_project_that_sets_only_one_keeps_the_others_default() -> None:
    caps = run_settings("[turn_caps]\nplanner = 7\n", None).turn_caps

    # FR-6.
    assert caps.planner == 7
    assert caps.plan_reviewer == 100


@pytest.mark.parametrize("role", ["planner", "plan_reviewer"])
def test_turn_cap_below_1_is_refused(role: str) -> None:
    # FR-26.
    with pytest.raises(
        SettingsError,
        match=rf"turn_caps\.{role}: Input should be greater than or equal to 1",
    ):
        run_settings(f"[turn_caps]\n{role} = 0\n", None)
