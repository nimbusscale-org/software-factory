from software_factory.config import CheckDocs, CheckTests, Settings, TurnCaps
from software_factory.loop.settings import run_settings

DEFAULTS = Settings(
    rounds=2,
    turn_caps=TurnCaps(
        implementer=100,
        quality_reviewer=100,
        doc_reviewer=100,
        fact_checker=100,
        fix_validator=100,
        planner=100,
        plan_reviewer=100,
    ),
    check_docs=CheckDocs(ignore=[]),
    check_tests=CheckTests(ignore=[]),
)


def test_project_with_no_settings_file_gets_the_defaults() -> None:
    # FR-32, FR-6.
    assert run_settings(None, None) == DEFAULTS


def test_setting_the_project_leaves_out_keeps_its_default() -> None:
    settings = run_settings("[turn_caps]\nimplementer = 40\n", None)

    # FR-32, FR-6.
    assert settings == Settings(
        rounds=2,
        turn_caps=TurnCaps(
            implementer=40,
            quality_reviewer=100,
            doc_reviewer=100,
            fact_checker=100,
            fix_validator=100,
            planner=100,
            plan_reviewer=100,
        ),
        check_docs=CheckDocs(ignore=[]),
        check_tests=CheckTests(ignore=[]),
    )


def test_project_sets_the_doc_reviewers_turn_cap() -> None:
    settings = run_settings("[turn_caps]\ndoc_reviewer = 30\n", None)

    # FR-6.
    assert settings.turn_caps.doc_reviewer == 30


def test_project_sets_the_fact_checkers_turn_cap() -> None:
    settings = run_settings("[turn_caps]\nfact_checker = 30\n", None)

    # FR-6.
    assert settings.turn_caps.fact_checker == 30


def test_rounds_from_the_command_win_over_the_project() -> None:
    # FR-32.
    assert run_settings("rounds = 1\n", 5).rounds == 5
