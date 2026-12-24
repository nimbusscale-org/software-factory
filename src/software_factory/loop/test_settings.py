import re
from typing import TYPE_CHECKING

import pytest

from software_factory.config import CONFIG_FILE, TurnBudgets
from software_factory.loop.settings import SettingsError, project_settings

if TYPE_CHECKING:
    from pathlib import Path


def config_with_turn_budgets(folder: Path, budgets: dict[str, int]) -> Path:
    """A copy of the factory's config whose default turn budgets are `budgets`."""
    lines = "".join(f"{role} = {budget}\n" for role, budget in budgets.items())
    text, count = re.subn(
        r"^(\[settings\.turn_budgets\]\n)(?:[^\[\n].*\n)*",
        rf"\g<1>{lines}",
        CONFIG_FILE.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert count == 1, "The factory's config has no [settings.turn_budgets]."
    config = folder / "factory.toml"
    config.write_text(text, encoding="utf-8")
    return config


def test_setting_the_project_leaves_out_gets_the_factorys_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    defaults = {role: n for n, role in enumerate(TurnBudgets.model_fields, start=7)}
    config = config_with_turn_budgets(tmp_path, defaults)
    monkeypatch.setattr("software_factory.config.CONFIG_FILE", config)

    no_file = project_settings(None).turn_budgets
    one_set = project_settings("[turn_budgets]\nimplementer = 40\n").turn_budgets

    # FR-528-2.
    assert no_file.model_dump() == defaults
    assert one_set.model_dump() == {**defaults, "implementer": 40}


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
