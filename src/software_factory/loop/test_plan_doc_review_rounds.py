from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    MAKEFILE_WITH_TEST,
    DocReview,
    SeenReviewCopies,
    doc_finding,
    doc_reviewer_turn,
    push_files,
)
from software_factory.loop.planning import SettledPlan
from software_factory.loop.test_planning_loop import (
    CONCERN,
    DECLINE_REASON,
    NEEDS_TILES,
    SPEC_EDIT,
    declines,
    plan,
    planner_turn,
    reviewer_turn,
)
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PLANNER
from software_factory.roles.run import RoleFailedError

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage, RoleTurn

TEST_FILE = "tests/needs_tiles.sh"
EDITS = {TEST_FILE: NEEDS_TILES, "docs/functional-spec.md": SPEC_EDIT}
IMPORTANT = "The item doesn't say how many tiles each player gets."
OLD = "The Terms section has no entry for a tile."
NIT = "The item's sentence is long."


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    return author


def answer(*answers: JsonValue) -> RoleTurn:
    return planner_turn({}, [TEST_FILE], list(answers))


def test_second_doc_review_gets_what_became_of_each_first_finding(
    remote: Path, tmp_path: Path
) -> None:
    first = DocReview(
        findings=[doc_finding("important", IMPORTANT), doc_finding("pre_existing", OLD)]
    )
    roles = ScriptedQuery(
        [
            planner_turn(EDITS, [TEST_FILE]),
            reviewer_turn([CONCERN]),
            doc_reviewer_turn(first),
            answer(declines("C1-1"), declines("D1-1")),
            reviewer_turn([], verdict="passed"),
            doc_reviewer_turn(),
        ]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # TR-58: the doc reviewer's own findings from its first review, and not the
    # planner's reason. FR-158: what became of each, as in a round's review.
    second = roles.prompts_of(DOC_REVIEWER)[1]
    assert "### D1-1, an important finding, declined by the planner" in second
    assert "### D1-2, a pre-existing finding, not given to the planner" in second
    assert DECLINE_REASON not in second
    # FR-145: the second review gets the planner's answer to the doc reviewer's finding.
    second_review = roles.prompts_of(PLAN_REVIEWER)[1]
    assert "### D1-1, declined by the planner" in second_review
    assert IMPORTANT in second_review
    # FR-151: the doc reviewer's finding the planner declined is kept with its reason.
    assert isinstance(outcome, SettledPlan)
    assert [d.reason for d in outcome.declined] == [DECLINE_REASON, DECLINE_REASON]
    assert IMPORTANT in outcome.declined[1].point


def test_second_doc_reviews_finding_goes_to_the_planner_with_no_third_review(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(EDITS, [TEST_FILE]),
            reviewer_turn([CONCERN]),
            doc_reviewer_turn(),
            answer(declines("C1-1")),
            reviewer_turn([], verdict="passed"),
            doc_reviewer_turn(DocReview(findings=[doc_finding("nit", NIT)])),
            answer({"point_id": "D2-1", "taken": False, "reason": ""}),
        ]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-148, FR-159.
    assert isinstance(outcome, SettledPlan)
    assert "### D2-1, a nit" in roles.prompts_of(PLANNER)[2]
    assert len(roles.prompts_of(PLAN_REVIEWER)) == 2
    assert len(roles.prompts_of(DOC_REVIEWER)) == 2


def test_planner_that_leaves_out_a_doc_finding_fails_its_job(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(EDITS, [TEST_FILE]),
            reviewer_turn([]),
            doc_reviewer_turn(
                DocReview(findings=[doc_finding("important", IMPORTANT)])
            ),
            answer(),
        ]
    )

    # FR-144.
    with pytest.raises(RoleFailedError, match="It left out D1-1"):
        plan(roles, remote, tmp_path / "home")


def test_binary_file_last_in_the_planners_edits_reaches_the_review_copy(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    diagram = "docs/zdiagram.png"
    (author / diagram).write_bytes(b"\x89PNG\x00\x01\x02")
    run_git("add", diagram, cwd=author)
    run_git("commit", "--quiet", "--message", "Add the diagram", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)
    edited = b"\x89PNG\x00\x03\x04\x05"
    edit = planner_turn(EDITS, [TEST_FILE])

    def play(cwd: Path) -> list[RawMessage]:
        (cwd / diagram).write_bytes(edited)
        return edit.play(cwd)

    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [
            replace(edit, play=play),
            reviewer_turn([]),
            doc_reviewer_turn(seen=seen),
        ]
    )

    plan(roles, remote, tmp_path / "home")

    # Bug: a binary file that came last in the planner's edits was left out of the
    # doc reviewer's review copy.
    [copy] = seen.copies
    assert (copy / diagram).read_bytes() == edited
    assert run_git("diff", "HEAD", "--name-only", cwd=copy).splitlines() == [
        "docs/functional-spec.md",
        diagram,
    ]
