import pytest

from software_factory.loop.settings import SettingsError, project_settings


def test_project_sets_the_planner_and_plan_reviewer_turn_budgets() -> None:
    settings = project_settings("[turn_budgets]\nplanner = 7\nplan_reviewer = 9\n")

    # FR-528-2.
    assert settings.turn_budgets.planner == 7
    assert settings.turn_budgets.plan_reviewer == 9


@pytest.mark.parametrize("role", ["planner", "plan_reviewer"])
def test_turn_budget_below_1_is_refused(role: str) -> None:
    # FR-26.
    with pytest.raises(
        SettingsError,
        match=rf"turn_budgets\.{role}: Input should be greater than or equal to 1",
    ):
        project_settings(f"[turn_budgets]\n{role} = 0\n")
