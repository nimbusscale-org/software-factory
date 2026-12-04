from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    ISSUE_BODY,
    ISSUE_NUMBER,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.plan_comment import plan_comment
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER, implementer
from software_factory.roles.planner import Plan

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.fake_github import FakeGitHub


def tiles_run(github: FakeGitHub, remote: Path, home: Path) -> ScriptedQuery:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    start_run(services(github, roles, remote, home))
    return roles


def system_prompt(roles: ScriptedQuery) -> str:
    [options] = roles.options_of(IMPLEMENTER.name)
    assert isinstance(options.system_prompt, dict)
    return str(options.system_prompt.get("append"))


def test_implementer_of_a_run_on_a_settled_plan_is_told_to_follow_it(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    comment = plan_comment(
        plan=Plan(approach="Draw the tiles.", decisions=[], test_files=[]),
        spec_diff="",
        declined=[],
        unsettled_reason=None,
    )
    github.comments[github.issue(ISSUE_NUMBER).id] = [comment]

    roles = tiles_run(github, remote, tmp_path / "home")

    # FR-154: the prompt has the section that says to follow the plan.
    assert system_prompt(roles) == implementer((), has_plan=True).prompt
    [first_prompt] = roles.prompts_of(IMPLEMENTER.name)
    # TR-22: the first message gives the issue's body and its plan comment, each in
    # the tags the prompt's section names.
    assert f"<issue>\n{ISSUE_BODY.strip()}\n</issue>" in first_prompt
    assert f"<plan_comment>\n{comment.strip()}\n</plan_comment>" in first_prompt


def test_implementer_of_a_run_with_no_plan_comment_gets_no_plan(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()

    roles = tiles_run(github, remote, tmp_path / "home")

    # FR-2: with no plan comment, the implementer gets the issue's body alone, and
    # no section on a plan.
    assert system_prompt(roles) == IMPLEMENTER.prompt
    assert roles.prompts_of(IMPLEMENTER.name) == [ISSUE_BODY]
