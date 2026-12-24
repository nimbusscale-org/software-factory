from software_factory.loop.settings import project_settings


def test_project_sets_the_fix_validators_turn_budget() -> None:
    settings = project_settings("[turn_budgets]\nfix_validator = 30\n")

    # FR-528-2.
    assert settings.turn_budgets.fix_validator == 30
