import pytest

from software_factory.config import (
    CheckDocs,
    CheckTests,
    ProtectedFiles,
    Settings,
    TurnBudgets,
)
from software_factory.loop.settings import SettingsError, project_settings

DEFAULTS = Settings(
    time_zone="America/New_York",
    deployed=False,
    turn_budgets=TurnBudgets(
        implementer=100,
        quality_reviewer=100,
        doc_reviewer=100,
        decision_reviewer=100,
        fact_checker=100,
        fix_validator=100,
        planner=100,
        plan_reviewer=100,
    ),
    check_docs=CheckDocs(ignore=[]),
    check_tests=CheckTests(ignore=[]),
    protected_files=ProtectedFiles(paths=[]),
)


def test_project_with_no_settings_file_gets_the_defaults() -> None:
    # FR-528-2.
    assert project_settings(None) == DEFAULTS


def test_setting_the_project_leaves_out_keeps_its_default() -> None:
    settings = project_settings("[turn_budgets]\nimplementer = 40\n")

    # FR-528-2.
    assert settings == Settings(
        time_zone="America/New_York",
        deployed=False,
        turn_budgets=TurnBudgets(
            implementer=40,
            quality_reviewer=100,
            doc_reviewer=100,
            decision_reviewer=100,
            fact_checker=100,
            fix_validator=100,
            planner=100,
            plan_reviewer=100,
        ),
        check_docs=CheckDocs(ignore=[]),
        check_tests=CheckTests(ignore=[]),
        protected_files=ProtectedFiles(paths=[]),
    )


def test_project_sets_the_doc_reviewers_turn_budget() -> None:
    settings = project_settings("[turn_budgets]\ndoc_reviewer = 30\n")

    # FR-528-2.
    assert settings.turn_budgets.doc_reviewer == 30


def test_project_sets_the_fact_checkers_turn_budget() -> None:
    settings = project_settings("[turn_budgets]\nfact_checker = 30\n")

    # FR-528-2.
    assert settings.turn_budgets.fact_checker == 30


@pytest.mark.parametrize("entry", ["/ruff.toml", ""])
def test_protected_file_entry_that_isnt_a_path_from_the_root_isnt_valid(
    entry: str,
) -> None:
    # FR-26, TD-647-1.
    with pytest.raises(SettingsError, match="path from the repo's root"):
        project_settings(f'[protected_files]\npaths = ["{entry}"]\n')
