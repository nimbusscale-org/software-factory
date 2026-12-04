from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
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
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.planner import Plan, PlanDecision

if TYPE_CHECKING:
    from pathlib import Path

APPROACH = "Write the tiles to TILES.md, one tile to a line, in the list's order."
DECISION = "An empty tile list writes an empty TILES.md, with no error."


def settled_plan() -> str:
    return plan_comment(
        plan=Plan(
            approach=APPROACH,
            decisions=[
                PlanDecision(
                    about="Write each tile.",
                    unclear="What an empty tile list writes.",
                    decision=DECISION,
                )
            ],
            test_files=[],
        ),
        spec_diff="",
        declined=[],
        unsettled_reason=None,
    )


def test_run_on_a_settled_plan_builds_to_it(remote: Path, tmp_path: Path) -> None:
    github = fake_github()
    github.comments[github.issue(ISSUE_NUMBER).id] = [
        "Looks good to me.",
        settled_plan(),
    ]
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-129: the run goes from admission to the implementation phase, and opens its
    # PR.
    assert len(github.pull_requests) == 1
    [first_prompt, *_] = roles.prompts_of(IMPLEMENTER.name)
    # TR-22, FR-154: the implementer gets the plan comment.
    assert APPROACH in first_prompt
    assert DECISION in first_prompt


def test_implementer_gets_no_other_comment_on_the_issue(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    github.comments[github.issue(ISSUE_NUMBER).id] = [
        "Use a random order after all.",
        settled_plan(),
    ]
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(github, roles, remote, tmp_path / "home"))

    [first_prompt, *_] = roles.prompts_of(IMPLEMENTER.name)
    # TR-22: of the issue's comments, the implementer has access only to the plan
    # comment.
    assert APPROACH in first_prompt
    assert "Use a random order after all." not in first_prompt
