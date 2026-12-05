from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import SeenReviewCopies, push_files_to
from software_factory.loop.test_planning_loop import (
    BLUEPRINT,
    DECLINE_REASON,
    DRAFT,
    FINISHED,
    HEAD_BRANCH,
    HOW_LONG,
    IMPORTANT,
    PLANNER_SESSION,
    answer,
    finding,
    finished,
    plan,
    planner_turn,
    review,
    reviewer_turn,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.planner import PLANNER
from software_factory.roles.run import RoleFailedError

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

# A spec file the planner adds in its first answer, and deletes in its second.
ADDED = "docs/tile-cache-terms.md"


@pytest.fixture
def head_branch_remote(author: Path, remote: Path) -> Path:
    """The remote, with the PR's head branch holding the draft blueprint."""
    run_git("switch", "--quiet", "--create", HEAD_BRANCH, cwd=author)
    push_files_to(author, {BLUEPRINT: DRAFT}, HEAD_BRANCH)
    run_git("switch", "--quiet", "main", cwd=author)
    return remote


@pytest.mark.parametrize(
    ("first_verdict", "second_verdict"),
    [
        pytest.param("passed", None, id="a verdict in the first review"),
        pytest.param(None, None, id="no verdict in the second review"),
    ],
)
def test_plan_review_with_a_verdict_in_the_wrong_review_aborts_its_job(
    head_branch_remote: Path,
    tmp_path: Path,
    first_verdict: str | None,
    second_verdict: str | None,
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review([finding(IMPORTANT, "important")], first_verdict)),
            planner_turn(
                finished(
                    [HOW_LONG], [answer("P1-1", taken=False, reason=DECLINE_REASON)]
                )
            ),
            reviewer_turn(review(verdict=second_verdict)),
        ]
    )

    # FR-406-14: only the second review passes the PR's changes or sends them to the
    # owner.
    with pytest.raises(RoleFailedError, match="verdict"):
        plan(roles, head_branch_remote, tmp_path / "home")


@pytest.mark.parametrize(
    "answers",
    [
        pytest.param(
            [answer("P1-1", taken=True), answer("P1-1", taken=True)],
            id="a finding answered twice",
        ),
        pytest.param(
            [answer("P1-1", taken=True), answer("P1-2", taken=True)],
            id="an ID it didn't get",
        ),
    ],
)
def test_planner_answer_that_doesnt_answer_each_finding_once_aborts_its_job(
    head_branch_remote: Path, tmp_path: Path, answers: list[JsonValue]
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review([finding(IMPORTANT, "important")])),
            planner_turn(finished([HOW_LONG], answers)),
            reviewer_turn(review(verdict="passed")),
        ]
    )

    # FR-406-12: the planner takes or declines each finding it got, once.
    with pytest.raises(RoleFailedError, match="P1-"):
        plan(roles, head_branch_remote, tmp_path / "home")


def changing_planner_turn(
    result: dict[str, JsonValue], files: dict[str, str | None]
) -> RoleTurn:
    """The planner writes each file in `files`, deletes each one whose text is None,
    and hands back `result`."""

    def play(cwd: Path) -> list[RawMessage]:
        for name, text in files.items():
            if text is None:
                (cwd / name).unlink()
            else:
                (cwd / name).write_text(text, encoding="utf-8")
        return [result_message(structured_output=result, session_id=PLANNER_SESSION)]

    return RoleTurn(PLANNER, play)


def test_plan_reviewers_copy_holds_the_planners_changes_as_they_stand(
    head_branch_remote: Path, tmp_path: Path
) -> None:
    seen = SeenReviewCopies(tmp_path / "seen")
    roles = ScriptedQuery(
        [
            changing_planner_turn(
                finished([HOW_LONG]), {BLUEPRINT: FINISHED, ADDED: "Terms.\n"}
            ),
            reviewer_turn(review([finding(IMPORTANT, "important")]), seen=seen),
            changing_planner_turn(
                finished([HOW_LONG], [answer("P1-1", taken=True)]), {ADDED: None}
            ),
            reviewer_turn(review(verdict="passed"), seen=seen),
        ]
    )
    head = run_git("rev-parse", f"refs/heads/{HEAD_BRANCH}", cwd=head_branch_remote)

    plan(roles, head_branch_remote, tmp_path / "home")

    first, second = seen.copies
    # TR-406-2: each review's copy is the PR's head branch, with the planner's changes
    # as they stood when the review began.
    assert (first / ADDED).read_text(encoding="utf-8") == "Terms.\n"
    assert not (second / ADDED).exists()
    for copy in seen.copies:
        assert (copy / BLUEPRINT).read_text(encoding="utf-8") == FINISHED
        assert run_git("rev-parse", "HEAD", cwd=copy) == head
        assert run_git("show", f"HEAD:{BLUEPRINT}", cwd=copy) == DRAFT.rstrip("\n")
