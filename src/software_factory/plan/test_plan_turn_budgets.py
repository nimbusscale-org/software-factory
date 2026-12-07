from typing import TYPE_CHECKING

from software_factory.loop.conftest import doc_reviewer_turn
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
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PLANNER

if TYPE_CHECKING:
    from pathlib import Path


def test_plan_command_gives_each_role_150_percent_of_its_turn_budget(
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
    # FR-558-1, FR-558-2: each role gets the factory's default budget of 100.
    assert [options.max_turns for options in roles.options_of(PLANNER)] == [150]
    assert [options.max_turns for options in roles.options_of(PLAN_REVIEWER)] == [150]
    assert [options.max_turns for options in roles.options_of(DOC_REVIEWER)] == [150]
