from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_settings,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

NAMES_NO_RULE = "def test_deals_seven_tiles():\n    assert 7 == 7\n"
NAMES_A_BUG = (
    "def test_deals_seven_tiles():\n"
    "    # Bug: the deal skipped the last player.\n"
    "    assert 7 == 7\n"
)


def test_test_that_names_no_rule_goes_back_to_the_implementer_before_any_review(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"test_tiles.py": NAMES_NO_RULE}, "Test the tiles"),
            implementer_turn({"test_tiles.py": NAMES_A_BUG}, "Name the rule"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-169, FR-794-1: the test check failed the check step on the first result, and
    # the failure went back to the implementer before any reviewer started.
    assert [call.role for call in roles.calls[:2]] == [IMPLEMENTER.name] * 2
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert "test_tiles.py" in retry_prompt
    assert "test_deals_seven_tiles" in retry_prompt
    assert len(github.pull_requests) == 1


def test_run_on_a_project_that_sets_the_test_checks_ignore_list_isnt_refused(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_settings(author, '[check_tests]\nignore = ["fixtures/"]\n')
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-26: `[check_tests] ignore` is a valid setting.
    assert not roles.turns
    assert len(github.pull_requests) == 1
