from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.loop.conftest import doc_reviewer_turn
from software_factory.loop.planning import (
    BlueprintReady,
    PlannerQuestions,
    PlanningAborted,
)
from software_factory.plan.test_plan import (
    BLUEPRINT,
    DRAFT,
    FINISHED,
    HEAD_BRANCH,
    QUESTION,
    open_pull_request,
    planner_result,
    planner_turn,
    reviewer_turn,
    start_plan,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.planner import PLANNER

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.roles.fake_agent_sdk import RawMessage


def head_commit(remote: Path) -> str:
    return run_git("rev-parse", f"refs/heads/{HEAD_BRANCH}", cwd=remote).strip()


def head_file(remote: Path, path: str) -> str:
    return run_git("show", f"refs/heads/{HEAD_BRANCH}:{path}", cwd=remote)


def push_other_commit(author: Path, remote: Path) -> str:
    """Pushes a commit to the head branch from the author's clone, and hands back the
    head branch's commit."""
    run_git("switch", "--quiet", HEAD_BRANCH, cwd=author)
    run_git("commit", "--quiet", "--allow-empty", "--message", "Note it", cwd=author)
    run_git("push", "--quiet", "origin", HEAD_BRANCH, cwd=author)
    run_git("switch", "--quiet", "main", cwd=author)
    return head_commit(remote)


def test_planners_changes_are_pushed_to_the_head_branch(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    before = head_commit(remote)
    roles = ScriptedQuery(
        [
            planner_turn(planner_result("finished"), blueprint=FINISHED),
            reviewer_turn(),
            doc_reviewer_turn(),
        ]
    )

    plan = start_plan(github, roles, remote, tmp_path / "home")

    assert isinstance(plan.outcome, BlueprintReady)
    # FR-406-32: the planner's changes go on top of the head branch as it was.
    assert head_file(remote, BLUEPRINT) == FINISHED.rstrip("\n")
    run_git("merge-base", "--is-ancestor", before, head_commit(remote), cwd=remote)


def test_planners_changes_are_pushed_when_it_has_questions(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    roles = ScriptedQuery(
        [planner_turn(planner_result("questions", [QUESTION]), blueprint=FINISHED)]
    )

    plan = start_plan(github, roles, remote, tmp_path / "home")

    assert isinstance(plan.outcome, PlannerQuestions)
    # FR-406-32.
    assert head_file(remote, BLUEPRINT) == FINISHED.rstrip("\n")


def test_push_that_fails_aborts_the_plan(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    others: list[str] = []

    def play(cwd: Path) -> list[RawMessage]:
        # Someone pushes to the head branch while the planner works. The role runs in
        # the event loop, and `run_git` starts one of its own, so it runs in a thread.
        with ThreadPoolExecutor(max_workers=1) as thread:
            others.append(thread.submit(push_other_commit, author, remote).result())
        (cwd / BLUEPRINT).write_text(FINISHED, encoding="utf-8")
        result = planner_result("questions", [QUESTION])
        return [result_message(structured_output=result, session_id="planner")]

    roles = ScriptedQuery([RoleTurn(PLANNER, play)])

    plan = start_plan(github, roles, remote, tmp_path / "home")

    # FR-406-24: the push that fails aborts the plan, and leaves the other push as it
    # is.
    assert isinstance(plan.outcome, PlanningAborted)
    assert plan.outcome.reason.strip()
    assert [head_commit(remote)] == others
    assert head_file(remote, BLUEPRINT) == DRAFT.rstrip("\n")
    # FR-406-25.
    assert "The blueprint isn't ready." in plan.printed()
