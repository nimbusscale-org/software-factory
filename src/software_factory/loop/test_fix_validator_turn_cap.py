from software_factory.loop.settings import run_settings


def test_project_sets_the_fix_validators_turn_cap() -> None:
    settings = run_settings("[turn_caps]\nfix_validator = 30\n", None)

    # FR-6.
    assert settings.turn_caps.fix_validator == 30


def test_fix_validator_gets_the_factorys_default_turn_cap() -> None:
    caps = run_settings("[turn_caps]\nimplementer = 40\n", None).turn_caps

    # FR-6: without a setting from the project, it gets the factory's default.
    assert caps.fix_validator == 100
