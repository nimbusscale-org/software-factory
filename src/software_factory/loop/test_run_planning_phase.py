import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.github.fake_github import (
    REPO,
    FakeGitHub,
    FakeIssue,
    FakeOption,
)
from software_factory.loop.conftest import (
    ISSUE_BODY,
    ISSUE_NUMBER,
    MAKEFILE_WITH_TEST,
    RUN_BRANCH,
    board_status,
    push_files,
    services,
    start_run,
)
from software_factory.loop.plan_comment import PlanState, read_plan
from software_factory.loop.run import RunEndedError
from software_factory.loop.test_planning_loop import (
    CONCERN,
    NEEDS_TILES,
    TO_OWNER,
    declines,
    planner_turn,
    reviewer_turn,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.planner import PLANNER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

PARENT_NUMBER = 3
QUESTION = "Which file format do the tiles use?"
TEST_FILE = "tests/needs_tiles.sh"


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    return author


def github_with_parent() -> FakeGitHub:
    return FakeGitHub(
        issues=[
            FakeIssue(number=PARENT_NUMBER, title="Build the game", body="## Goal\n"),
            FakeIssue(
                number=ISSUE_NUMBER,
                title="Add the tiles",
                body=ISSUE_BODY,
                parent=PARENT_NUMBER,
            ),
        ]
    )


def set_status(github: FakeGitHub, number: int, name: str) -> None:
    board = github.board
    option = next((o for o in board.options if o.name == name), None)
    if option is None:
        option = FakeOption(id=f"opt-{name}", name=name)
        board.options.append(option)
    board.items[github.issue(number).id] = option.id


def questions_turn(statuses: list[str | None], github: FakeGitHub) -> RoleTurn:
    """The planner keeps the issue's status as it starts, and hands back a question."""

    def play(_: Path) -> list[RawMessage]:
        statuses.append(board_status(github))
        result: JsonValue = {
            "status": "questions",
            "questions": [QUESTION],
            "plan": None,
            "answers": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(PLANNER, play)


def run_ended(
    github: FakeGitHub, roles: ScriptedQuery, remote: Path, home: Path
) -> str:
    with pytest.raises(RunEndedError) as ended:
        start_run(services(github, roles, remote, home))
    return str(ended.value)


def test_run_on_an_issue_with_no_plan_comment_plans_it(
    remote: Path, tmp_path: Path
) -> None:
    github = github_with_parent()
    set_status(github, PARENT_NUMBER, "Ready")
    statuses: list[str | None] = []
    roles = ScriptedQuery([questions_turn(statuses, github)])

    run_ended(github, roles, remote, tmp_path / "home")

    # FR-128.
    assert len(roles.prompts_of(PLANNER)) == 1
    # FR-156.
    assert statuses == ["Planning"]
    # FR-157.
    assert github.board.status_of(github.issue(PARENT_NUMBER)) == "In development"


def test_planner_questions_end_the_run_with_them_in_the_comment(
    remote: Path, tmp_path: Path
) -> None:
    github = github_with_parent()
    roles = ScriptedQuery([questions_turn([], github)])

    reason = run_ended(github, roles, remote, tmp_path / "home")

    # FR-132, FR-133.
    assert QUESTION in reason
    comments = github.comments[github.issue(ISSUE_NUMBER).id]
    assert QUESTION in comments[-1]
    assert board_status(github) == "Needs attention"
    # FR-34: a run that ends in planning pushes no run branch.
    assert run_git("branch", "--list", RUN_BRANCH, cwd=remote) == ""


def unsettled_roles(files: dict[str, str]) -> ScriptedQuery:
    return ScriptedQuery(
        [
            planner_turn(files, [TEST_FILE]),
            reviewer_turn([CONCERN]),
            planner_turn({}, [TEST_FILE], [declines("C1-1")]),
            reviewer_turn([], verdict="to_owner", to_owner_reason=TO_OWNER),
        ]
    )


def test_unsettled_plan_is_posted_and_ends_the_run(
    remote: Path, tmp_path: Path
) -> None:
    github = github_with_parent()

    roles = unsettled_roles({TEST_FILE: NEEDS_TILES})

    run_ended(github, roles, remote, tmp_path / "home")

    plan = asyncio.run(read_plan(github, REPO, ISSUE_NUMBER))
    # FR-147, FR-150.
    assert plan is not None
    assert plan.state == PlanState.UNSETTLED
    # FR-152.
    assert TO_OWNER in plan.body
    assert board_status(github) == "Needs attention"
    assert run_git("branch", "--list", RUN_BRANCH, cwd=remote) == ""


def long_plan_turn(answers: list[JsonValue]) -> RoleTurn:
    """The planner writes its test file, and hands back a plan whose approach is
    longer than a comment on GitHub can hold."""

    def play(cwd: Path) -> list[RawMessage]:
        (cwd / "tests").mkdir(exist_ok=True)
        (cwd / TEST_FILE).write_text(NEEDS_TILES)
        plan: JsonValue = {
            "approach": "Draw the tiles. " * 5000,
            "decisions": [],
            "test_files": [TEST_FILE],
        }
        result: JsonValue = {
            "status": "plan",
            "questions": [],
            "plan": plan,
            "answers": answers,
        }
        return [result_message(structured_output=result, session_id="planner")]

    return RoleTurn(PLANNER, play)


def test_plan_too_long_for_a_comment_ends_the_run(remote: Path, tmp_path: Path) -> None:
    github = github_with_parent()
    roles = ScriptedQuery(
        [
            long_plan_turn([]),
            reviewer_turn([CONCERN]),
            long_plan_turn([declines("C1-1")]),
            reviewer_turn([], verdict="to_owner", to_owner_reason=TO_OWNER),
        ]
    )

    run_ended(github, roles, remote, tmp_path / "home")

    # FR-153: the run ends, and posts no plan comment cut short.
    assert asyncio.run(read_plan(github, REPO, ISSUE_NUMBER)) is None
    assert board_status(github) == "Needs attention"
