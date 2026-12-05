from software_factory.config import CheckDocs, CheckTests, Settings, TurnCaps
from software_factory.loop.settings import project_settings

DEFAULTS = Settings(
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
    # FR-6.
    assert project_settings(None) == DEFAULTS


def test_setting_the_project_leaves_out_keeps_its_default() -> None:
    settings = project_settings("[turn_caps]\nimplementer = 40\n")

    # FR-6.
    assert settings == Settings(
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
    settings = project_settings("[turn_caps]\ndoc_reviewer = 30\n")

    # FR-6.
    assert settings.turn_caps.doc_reviewer == 30


def test_project_sets_the_fact_checkers_turn_cap() -> None:
    settings = project_settings("[turn_caps]\nfact_checker = 30\n")

    # FR-6.
    assert settings.turn_caps.fact_checker == 30

