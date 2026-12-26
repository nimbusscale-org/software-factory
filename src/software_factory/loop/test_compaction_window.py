"""Tests that each agent the factory starts or resumes gets the compaction window that's
set in the factory's config."""

import re
from pathlib import Path

import pytest

import software_factory
from software_factory.loop.conftest import (
    DocReview,
    doc_reviewer_turn,
    doc_to_check,
    fake_github,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.test_run_prompt_cache import (
    SPEC,
    TO_CHECK,
    fact_checker_turn,
)
from software_factory.plan.test_plan import (
    BLUEPRINT,
    DRAFT,
    FINISHED,
    open_pull_request,
    planner_result,
    planner_turn,
    reviewer_turn,
    start_plan,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.fake_fix_validator import accepting_fix_validator_turn
from software_factory.roles.implementer import IMPLEMENTER

FACTORY_CONFIG = Path(software_factory.__file__).parent / "factory.toml"
WINDOW = 123_456
# The environment variable Claude Code reads its compaction window from.
WINDOW_VARIABLE = "CLAUDE_CODE_AUTO_COMPACT_WINDOW"


@pytest.fixture(autouse=True)
def compaction_window(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Gives the factory's config the compaction window WINDOW."""
    text, changed = re.subn(
        r"^compaction_window_tokens = .*$",
        f"compaction_window_tokens = {WINDOW}",
        FACTORY_CONFIG.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert changed == 1, "factory.toml doesn't set compaction_window_tokens once."
    config = tmp_path / "factory.toml"
    config.write_text(text, encoding="utf-8")
    monkeypatch.setattr("software_factory.config.CONFIG_FILE", config)


def windows(roles: ScriptedQuery) -> list[tuple[str, str | None]]:
    """Each agent the factory started or resumed, with the window its session got."""
    return [(call.role, call.options.env.get(WINDOW_VARIABLE)) for call in roles.calls]


def test_each_agent_of_a_run_gets_the_compaction_window(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({SPEC: "# Functional spec\n\nDeal 7 tiles.\n"}, "Deal"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            fact_checker_turn(),
            implementer_turn({SPEC: "# Functional spec\n\nDeal 9 tiles.\n"}, "Fix"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    assert not roles.turns
    # The run resumed the implementer once.
    assert len(roles.options_of(IMPLEMENTER.name)) == 2
    # TR-806-1.
    assert windows(roles) == [(call.role, str(WINDOW)) for call in roles.calls]


def test_each_agent_of_the_plan_command_gets_the_compaction_window(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    roles = ScriptedQuery(
        [
            planner_turn(planner_result("finished"), blueprint=FINISHED),
            reviewer_turn(),
            doc_reviewer_turn(),
        ]
    )

    start_plan(github, roles, remote, tmp_path / "home")

    assert not roles.turns
    # TR-806-1.
    assert windows(roles) == [(call.role, str(WINDOW)) for call in roles.calls]
