import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.command import CommitId
from software_factory.git.working_copy import Remote
from software_factory.github.fake_github import REPO
from software_factory.github.issue import read_issue
from software_factory.loop.acceptance import AcceptanceTests
from software_factory.loop.conftest import (
    ACCEPTANCE_BRANCH,
    ISSUE_NUMBER,
    MAKEFILE_WITH_TEST,
    SeenReviewCopies,
    doc_reviewer_turn,
    fake_github,
    push_acceptance_branch,
    push_files,
)
from software_factory.loop.planning import PlanningContext, SettledPlan, plan_issue
from software_factory.loop.settings import run_settings
from software_factory.loop.test_planning_loop import (
    NEEDS_TILES,
    Outcome,
    plan,
    planner_turn,
    reviewer_turn,
)
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import RoleTurn, ScriptedQuery
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PLANNER
from software_factory.roles.run import RoleFailedError, RoleRunner

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.roles.fake_agent_sdk import RawMessage

SPEC = "docs/functional-spec.md"
# Passes only once the spec has the planner's item.
NEEDS_THE_ITEM = f"grep -q 'FR-1' {SPEC}\n"
OWNERS_TEST = "tests/owners.sh"


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    return author


def test_test_file_runs_on_the_default_branch_without_the_spec_edits(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(
                {"tests/item.sh": NEEDS_THE_ITEM, SPEC: "**FR-1.** Tiles.\n"},
                ["tests/item.sh"],
            ),
            reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-137, FR-126: the test passes in the planner's copy, and fails on the default
    # branch.
    assert isinstance(outcome, SettledPlan)
    assert len(roles.prompts_of(PLANNER)) == 1
    # FR-134: the planner's copy is as it left it once the check is done.
    assert "+**FR-1.** Tiles." in outcome.spec_diff
    assert outcome.test_files == {"tests/item.sh": NEEDS_THE_ITEM}


def test_test_file_on_the_default_branch_goes_back_and_then_aborts(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn({"Makefile": MAKEFILE_WITH_TEST}, ["Makefile"]),
            planner_turn({}, ["Makefile"]),
        ]
    )

    # FR-137, FR-139: the check FR-66 makes.
    with pytest.raises(RoleFailedError, match="`Makefile`"):
        plan(roles, remote, tmp_path / "home")
    # FR-138.
    assert "`Makefile` is on the default branch" in roles.prompts_of(PLANNER)[1]


def test_test_file_that_isnt_in_the_copy_goes_back_to_the_planner(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn({}, ["tests/tiles.sh", "../tiles.sh"]),
            planner_turn({"tests/tiles.sh": NEEDS_TILES}, ["tests/tiles.sh"]),
            reviewer_turn([]),
        ]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-138: each file the check fails, with what it found.
    retry = roles.prompts_of(PLANNER)[1]
    assert "`tests/tiles.sh` isn't a new file in your copy" in retry
    assert "`../tiles.sh` isn't a path from the repo's root" in retry
    assert isinstance(outcome, SettledPlan)


def test_planners_change_to_an_acceptance_branch_file_is_put_back(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {OWNERS_TEST: "exit 1\n"})
    seen: dict[str, str] = {}

    def review(cwd: Path) -> list[RawMessage]:
        seen[OWNERS_TEST] = (cwd / OWNERS_TEST).read_text()
        seen["tiles"] = (cwd / "tests/tiles.sh").read_text()
        return reviewer_turn([]).play(cwd)

    roles = ScriptedQuery(
        [
            planner_turn(
                {OWNERS_TEST: "exit 0\n", "tests/tiles.sh": NEEDS_TILES},
                ["tests/tiles.sh"],
            ),
            RoleTurn(PLAN_REVIEWER, review),
        ]
    )

    tip = CommitId(run_git("rev-parse", ACCEPTANCE_BRANCH, cwd=author))
    acceptance = AcceptanceTests(ACCEPTANCE_BRANCH, tip, (OWNERS_TEST,))
    outcome = plan_with(roles, remote, tmp_path / "home", acceptance)

    # FR-136: the planner's change to the owner's file isn't part of its plan.
    assert isinstance(outcome, SettledPlan)
    assert OWNERS_TEST not in outcome.spec_diff
    # TR-56: the plan reviewer's copy holds the acceptance branch's files and the
    # planner's.
    assert seen[OWNERS_TEST] == "exit 1\n"
    assert seen["tiles"] == NEEDS_TILES
    # FR-141: the plan reviewer gets the plan and every acceptance test file.
    first_review = roles.prompts_of(PLAN_REVIEWER)[0]
    assert "Write the tiles to TILES.md." in first_review
    assert f"`{OWNERS_TEST}`" in first_review
    assert "`tests/tiles.sh`" in first_review


def test_doc_reviewers_copy_holds_the_default_branch_and_the_spec_edits_only(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {OWNERS_TEST: "exit 1\n"})
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [
            planner_turn(
                {"tests/tiles.sh": NEEDS_TILES, SPEC: "**FR-1.** Tiles.\n"},
                ["tests/tiles.sh"],
            ),
            reviewer_turn([]),
            doc_reviewer_turn(seen=seen),
        ]
    )

    tip = CommitId(run_git("rev-parse", ACCEPTANCE_BRANCH, cwd=author))
    acceptance = AcceptanceTests(ACCEPTANCE_BRANCH, tip, (OWNERS_TEST,))
    plan_with(roles, remote, tmp_path / "home", acceptance)

    # TR-58: the docs and code on the default branch, and the spec edit as the review
    # diff, with neither the acceptance branch's test files nor the planner's.
    [copy] = seen.copies
    assert run_git("diff", "HEAD", "--name-only", cwd=copy) == SPEC
    assert not (copy / OWNERS_TEST).exists()
    assert not (copy / "tests/tiles.sh").exists()
    assert "+**FR-1.** Tiles." in run_git("diff", "HEAD", cwd=copy)
    # TR-58: no acceptance test file's name.
    assert OWNERS_TEST not in roles.prompts_of(DOC_REVIEWER)[0]


def plan_with(
    roles: ScriptedQuery, remote: Path, home: Path, acceptance: AcceptanceTests
) -> Outcome:
    """Runs the planning phase, as `plan` does, on an issue with acceptance tests."""

    async def planned() -> Outcome:
        context = PlanningContext(
            issue=await read_issue(fake_github(), REPO, ISSUE_NUMBER),
            remote=Remote(str(remote)),
            acceptance=acceptance,
            settings=run_settings(None, None),
            runner=RoleRunner(roles),
            role_users=FAKE_ROLE_USERS,
            issue_tool=fake_issue_tool(()),
            pull_request_tool=fake_pull_request_tool(()),
            home=home,
        )
        return await plan_issue(context)

    return asyncio.run(planned())
