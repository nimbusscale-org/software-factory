from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.loop.conftest import push_files
from software_factory.plan.test_plan import (
    BLUEPRINT,
    DRAFT,
    HEAD_BRANCH,
    QUESTION,
    open_pull_request,
    planner_result,
    planner_turn,
    push_head,
    start_plan,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.planner import PLANNER

if TYPE_CHECKING:
    from pathlib import Path

RETIRED = "docs/blueprints/retired.md"


def test_blueprint_the_pr_deletes_isnt_one_it_changes(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {RETIRED: "# Done\n"})
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    run_git("switch", "--quiet", HEAD_BRANCH, cwd=author)
    run_git("rm", "--quiet", RETIRED, cwd=author)
    push_head(author, {})
    roles = ScriptedQuery([planner_turn(planner_result("questions", [QUESTION]))])

    start_plan(github, roles, remote, tmp_path / "home")

    # FR-406-2: a blueprint the PR deletes doesn't count, so the PR changes one.
    [message] = roles.prompts_of(PLANNER)
    assert BLUEPRINT in message
