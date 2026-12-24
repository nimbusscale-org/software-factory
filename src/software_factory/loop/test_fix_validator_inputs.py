"""Tests of what `run_fix_validator` gives the fix validator."""

import asyncio
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.conftest import run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.loop.answer_messages import FindingAnswers
from software_factory.loop.conftest import SeenReviewCopies
from software_factory.loop.fix_validation import run_fix_validator
from software_factory.loop.messages import TaskIssue
from software_factory.loop.reviewers import ReviewContext
from software_factory.loop.test_run_fix_validator import (
    DECLINE_REASON,
    ISSUE_BODY,
    PASSING_MAKEFILE,
    fix_validator_turn,
    important,
    project,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.git.review_copy import ReviewDiff


def review_context(
    roles: ScriptedQuery, repo: Path, diff: ReviewDiff, fix_validator_budget: int = 100
) -> ReviewContext:
    turn_budgets = factory_config().settings.turn_budgets
    return ReviewContext(
        RoleRunner(roles),
        repo,
        diff,
        turn_budgets.model_copy(update={"fix_validator": fix_validator_budget}),
        FAKE_ROLE_USERS,
        has_parent_issue=False,
    )


def test_each_finding_gets_its_own_answer(tmp_path: Path) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    roles = ScriptedQuery([fix_validator_turn(["R1-1", "R1-2"])])

    asyncio.run(
        run_fix_validator(
            review_context(roles, repo, diff),
            TaskIssue(ISSUE_BODY),
            [important("R1-1"), important("R1-2")],
            FindingAnswers(declined={"R1-2": DECLINE_REASON}),
        )
    )

    [prompt] = roles.prompts_of(FIX_VALIDATOR)
    fixed_part, declined_part = prompt.split("### R1-1")[1].split("### R1-2")
    # TR-439-1: the implementer's answer to each finding.
    assert "**The implementer's answer:** Fixed." in fixed_part
    assert DECLINE_REASON not in fixed_part
    assert "**The implementer's answer:** Declined" in declined_part
    assert DECLINE_REASON in declined_part


def test_validation_copy_has_one_commit(tmp_path: Path) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [fix_validator_turn(["R1-1"], lambda cwd: seen.keep(cwd, "validation"))]
    )

    asyncio.run(
        run_fix_validator(
            review_context(roles, repo, diff),
            TaskIssue(ISSUE_BODY),
            [important("R1-1")],
            FindingAnswers(),
        )
    )

    [kept] = seen.copies
    # TD-439-3.
    assert run_git("rev-list", "--count", "HEAD", cwd=kept).strip() == "1"
    assert "return tiles[0]" in run_git("show", "HEAD:src/tiles.py", cwd=kept)


def test_fix_validator_gets_150_percent_of_the_projects_turn_budget(
    tmp_path: Path,
) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    roles = ScriptedQuery([fix_validator_turn(["R1-1"])])

    asyncio.run(
        run_fix_validator(
            review_context(roles, repo, diff, fix_validator_budget=7),
            TaskIssue(ISSUE_BODY),
            [important("R1-1")],
            FindingAnswers(),
        )
    )

    [options] = roles.options_of(FIX_VALIDATOR)
    # FR-528-1, FR-528-2: 150% of 7, rounded down.
    assert options.max_turns == 10
