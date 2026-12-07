import asyncio
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.conftest import commit_file, run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.review_copy import ReviewDiff
from software_factory.github.review_findings import NumberedFinding, ReviewerFinding
from software_factory.loop.fact_check import run_fact_checker
from software_factory.loop.messages import ReviewedWork
from software_factory.loop.reviewers import ReviewContext
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

STILL_OPEN: JsonValue = {
    "finding_id": "R1-1",
    "tried": "Read the prompt.",
    "why_open": "Only a call to Claude would show it.",
    "what_to_check": "Run the prompt once.",
}


def test_fact_checker_gets_the_turn_cap_of_the_projects_turn_budget(
    tmp_path: Path,
) -> None:
    run_git("init", "--quiet", cwd=tmp_path)
    start = commit_file(tmp_path, "Makefile", "setup:\n\t@true\n")
    end = commit_file(tmp_path, "README.md", "Tiles.\n")
    result: JsonValue = {
        "status": "done",
        "reason": "1 left open.",
        "settled": [],
        "still_open": [STILL_OPEN],
    }
    roles = ScriptedQuery(
        [RoleTurn(FACT_CHECKER, lambda _: [result_message(structured_output=result)])]
    )
    turn_budgets = factory_config().settings.turn_budgets.model_copy(
        update={"fact_checker": 12}
    )
    review_context = ReviewContext(
        RoleRunner(roles),
        tmp_path,
        ReviewDiff(start=start, end=end),
        turn_budgets,
        FAKE_ROLE_USERS,
        has_parent_issue=False,
    )
    finding = ReviewerFinding(
        reviewer="quality reviewer",
        file="README.md",
        line=1,
        label="V1",
        mark="to_check",
        problem="A model may not answer in the shape the parser reads.",
        details=(),
        in_result="/findings/0",
    )

    asyncio.run(
        run_fact_checker(
            review_context,
            ReviewedWork(None),
            [NumberedFinding("R1-1", finding)],
            fake_issue_tool(()),
        )
    )

    # FR-558-1, FR-558-2.
    assert [options.max_turns for options in roles.options_of(FACT_CHECKER)] == [18]
