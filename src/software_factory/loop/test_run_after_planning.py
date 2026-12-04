"""Tests of a run whose plan is settled in its planning phase."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.loop.conftest import (
    ACCEPTANCE_BRANCH,
    ISSUE_BODY,
    ISSUE_NUMBER,
    MAKEFILE_WITH_TEST,
    DocReview,
    board_status,
    doc_reviewer_turn,
    doc_to_check,
    implementer_turn,
    issue_comments,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.plan_comment import read_plan
from software_factory.loop.run import RunEndedError
from software_factory.loop.test_planning_loop import (
    CONCERN,
    NEEDS_TILES,
    SPEC_EDIT,
    declines,
    planner_turn,
    reviewer_turn,
)
from software_factory.roles.fake_agent_sdk import RoleTurn, ScriptedQuery
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PLANNER

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

TEST_FILE = "tests/needs_tiles.sh"
TO_CHECK = "Whether the tile set has 100 tiles."


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    return author


def unplanned_github() -> FakeGitHub:
    issue = FakeIssue(number=ISSUE_NUMBER, title="Add the tiles", body=ISSUE_BODY)
    return FakeGitHub(issues=[issue])


def takes(point_id: str) -> JsonValue:
    return {"point_id": point_id, "taken": True, "reason": ""}


def test_run_folder_keeps_what_the_planner_and_the_plan_reviewer_handed_back(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn({TEST_FILE: NEEDS_TILES}, [TEST_FILE]),
            reviewer_turn([CONCERN]),
            planner_turn({}, [TEST_FILE], [declines("C1-1")]),
            reviewer_turn([], verdict="passed"),
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    planning_list = tmp_path / "planning.jsonl"
    run_services = services(unplanned_github(), roles, remote, tmp_path / "home")

    start_run(replace(run_services, planning_list=planning_list))

    entries = [json.loads(line) for line in planning_list.read_text().splitlines()]
    # FR-155.
    assert [entry["role"] for entry in entries] == [
        PLANNER,
        PLAN_REVIEWER,
        PLANNER,
        PLAN_REVIEWER,
    ]
    first_plan, first_review, answer, second_review = entries
    assert first_plan["result"]["plan"]["test_files"] == [TEST_FILE]
    assert first_review["result"]["concerns"][0]["concern"] == CONCERN
    assert first_review["concern_ids"] == {"C1-1": "/concerns/0"}
    assert answer["result"]["answers"][0]["point_id"] == "C1-1"
    assert second_review["result"]["verdict"] == "passed"


def test_finding_to_check_from_planning_doesnt_wait_on_the_owner(
    remote: Path, tmp_path: Path
) -> None:
    github = unplanned_github()
    roles = ScriptedQuery(
        [
            planner_turn(
                {TEST_FILE: NEEDS_TILES, "docs/functional-spec.md": SPEC_EDIT},
                [TEST_FILE],
            ),
            reviewer_turn([CONCERN]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            planner_turn({}, [TEST_FILE], [declines("C1-1"), takes("D1-1")]),
            reviewer_turn([], verdict="passed"),
            doc_reviewer_turn(),
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-159: the finding to check went to the planner.
    assert TO_CHECK in roles.prompts_of(PLANNER)[1]
    [opened] = github.pull_requests
    [pr_comment] = github.comments[opened.id]
    # FR-30: the PR comment lists only the rounds' findings to check.
    assert TO_CHECK not in pr_comment
    # FR-29, FR-104: only a finding to check from the rounds keeps the PR from the
    # owner.
    assert board_status(github) == "In review"
    # FR-76: no comment says the PR waits on the owner.
    assert issue_comments(github) == []


def test_acceptance_branch_changed_while_the_run_plans_keeps_its_change(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    owners_test = "tests/owner.sh"
    first = planner_turn({TEST_FILE: NEEDS_TILES}, [TEST_FILE])

    def plans_while_the_owner_pushes(cwd: Path) -> list[RawMessage]:
        # In a thread of its own, since the push runs git in an event loop of its own.
        with ThreadPoolExecutor() as pool:
            pool.submit(
                push_acceptance_branch, author, {owners_test: NEEDS_TILES}
            ).result()
        return first.play(cwd)

    roles = ScriptedQuery(
        [
            RoleTurn(PLANNER, plans_while_the_owner_pushes),
            reviewer_turn([CONCERN]),
            planner_turn({}, [TEST_FILE], [declines("C1-1")]),
            reviewer_turn([], verdict="passed"),
        ]
    )
    github = unplanned_github()

    with pytest.raises(RunEndedError):
        start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-136: the run puts its files on the acceptance branch only on the tip it read,
    # so the owner's change stays.
    files = run_git("ls-tree", "-r", "--name-only", ACCEPTANCE_BRANCH, cwd=remote)
    assert files.split("\n").count(owners_test) == 1
    assert TEST_FILE not in files.split("\n")
    # FR-149, FR-150: the plan comment never names a file the branch doesn't have.
    assert asyncio.run(read_plan(github, REPO, ISSUE_NUMBER)) is None
    assert board_status(github) == "Needs attention"


def settling_roles(first: RoleTurn, test_file: str = TEST_FILE) -> ScriptedQuery:
    """The planner's `first` turn, then a plan with `test_file` that the second review
    passes, and a round with no finding."""
    return ScriptedQuery(
        [
            first,
            reviewer_turn([CONCERN]),
            planner_turn({}, [test_file], [declines("C1-1")]),
            reviewer_turn([], verdict="passed"),
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )


def test_planners_test_file_that_can_run_still_can_on_the_acceptance_branch(
    remote: Path, tmp_path: Path
) -> None:
    first = planner_turn({TEST_FILE: NEEDS_TILES}, [TEST_FILE])

    def writes_a_file_that_can_run(cwd: Path) -> list[RawMessage]:
        messages = first.play(cwd)
        (cwd / TEST_FILE).chmod(0o755)
        return messages

    roles = settling_roles(RoleTurn(PLANNER, writes_a_file_that_can_run))

    start_run(services(unplanned_github(), roles, remote, tmp_path / "home"))

    # FR-149: the file keeps the mode that lets a project's test target run it.
    entry = run_git("ls-tree", ACCEPTANCE_BRANCH, "--", TEST_FILE, cwd=remote)
    assert entry.startswith("100755 ")


def test_planners_tests_go_on_an_acceptance_branch_that_adds_no_file(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    owners_test = "tests/owner.sh"
    push_acceptance_branch(author, {owners_test: NEEDS_TILES})
    run_git("switch", "--quiet", ACCEPTANCE_BRANCH, cwd=author)
    run_git("rm", "--quiet", owners_test, cwd=author)
    run_git("commit", "--quiet", "--message", "Drop the test", cwd=author)
    run_git("push", "--quiet", "origin", ACCEPTANCE_BRANCH, cwd=author)
    run_git("switch", "--quiet", "main", cwd=author)
    github = unplanned_github()
    roles = settling_roles(planner_turn({TEST_FILE: NEEDS_TILES}, [TEST_FILE]))

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-149: the planner's file goes on the branch's tip, which keeps its history.
    files = run_git("ls-tree", "-r", "--name-only", ACCEPTANCE_BRANCH, cwd=remote)
    assert TEST_FILE in files.split("\n")
    log = run_git("log", "--format=%s", ACCEPTANCE_BRANCH, cwd=remote)
    assert "Drop the test" in log.split("\n")
    assert len(github.pull_requests) == 1


def test_planners_tests_on_an_old_acceptance_branch_change_no_default_branch_file(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    old_file = "tests/old.sh"
    push_files(author, {old_file: "exit 1\n"})
    run_git("push", "--quiet", "origin", f"main:{ACCEPTANCE_BRANCH}", cwd=author)
    run_git("rm", "--quiet", old_file, cwd=author)
    run_git("commit", "--quiet", "--message", "Drop the old file", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)
    github = unplanned_github()
    first = planner_turn({old_file: NEEDS_TILES}, [old_file])
    roles = settling_roles(first, old_file)

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-149, FR-66: on the acceptance branch, the planner's file is new, though the
    # default branch had it where the branch left it.
    fork = run_git("merge-base", "main", ACCEPTANCE_BRANCH, cwd=remote)
    changes = run_git("diff", "--name-status", fork, ACCEPTANCE_BRANCH, cwd=remote)
    assert changes == f"A\t{old_file}"
    assert len(github.pull_requests) == 1
