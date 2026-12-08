import asyncio
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.conftest import commit_file, run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.review_copy import ReviewDiff
from software_factory.loop.decision_review import run_decision_reviewer
from software_factory.loop.messages import ReviewedWork, TaskIssue
from software_factory.loop.reviewers import ReviewContext
from software_factory.roles.decision_reviewer import DECISION_REVIEWER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.implementer import Decision
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue


def test_decision_reviewer_gets_the_turn_budget_the_project_sets(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    run_git("init", "--quiet", cwd=repo)
    start = commit_file(repo, "tiles.py", "HAND = 7\n")
    end = commit_file(repo, "tiles.py", "HAND = 9\n")
    result: JsonValue = {
        "status": "done",
        "reason": "Done.",
        "findings": [],
        "dropped": [],
    }
    roles = ScriptedQuery(
        [
            RoleTurn(
                DECISION_REVIEWER, lambda _: [result_message(structured_output=result)]
            )
        ]
    )
    budgets = factory_config().settings.turn_budgets.model_copy(
        update={"decision_reviewer": 8}
    )
    review_context = ReviewContext(
        RoleRunner(roles),
        repo,
        ReviewDiff(start=start, end=end),
        budgets,
        FAKE_ROLE_USERS,
        has_parent_issue=False,
    )

    asyncio.run(
        run_decision_reviewer(
            review_context,
            ReviewedWork(TaskIssue("## Why\n\nTiles.\n", number=7)),
            [],
            [Decision(text="Tiles.", unclear="How many.", decision="Nine.")],
            fake_issue_tool([]),
        )
    )

    [options] = roles.options_of(DECISION_REVIEWER)
    # FR-528-1, FR-528-2: 150% of the budget of 8.
    assert options.max_turns == 12
