from software_factory.loop.settings import project_settings


def test_project_sets_the_fix_validators_turn_budget() -> None:
    settings = project_settings("[turn_budgets]\nfix_validator = 30\n")

    # FR-558-2.
    assert settings.turn_budgets.fix_validator == 30


def test_fix_validator_gets_the_factorys_default_turn_budget() -> None:
    budgets = project_settings("[turn_budgets]\nimplementer = 40\n").turn_budgets

    # FR-558-2: without a setting from the project, it gets the factory's default.
    assert budgets.fix_validator == 100
