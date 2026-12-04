from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    MAKEFILE_WITH_TEST,
    DocReview,
    SeenReviewCopies,
    doc_finding,
    doc_reviewer_turn,
    doc_to_check,
    push_files,
)
from software_factory.loop.planning import SettledPlan
from software_factory.loop.test_planning_loop import (
    CONCERN,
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

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RoleTurn

TEST_FILE = "tests/needs_tiles.sh"
EDITS = {TEST_FILE: NEEDS_TILES, "docs/functional-spec.md": SPEC_EDIT}
IMPORTANT = "The item doesn't say how many tiles each player gets."
NIT = "The item's sentence is long."
OLD = "The Terms section has no entry for a tile."
TO_CHECK = "Whether the tile set has 100 tiles."


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    return author


def takes(point_id: str) -> JsonValue:
    return {"point_id": point_id, "taken": True, "reason": ""}


def first_plan() -> RoleTurn:
    return planner_turn(EDITS, [TEST_FILE])


def answer(*answers: JsonValue) -> RoleTurn:
    return planner_turn({}, [TEST_FILE], list(answers))


def test_doc_reviewer_reviews_the_plans_spec_edits_next_to_each_plan_review(
    remote: Path, tmp_path: Path
) -> None:
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [
            first_plan(),
            reviewer_turn([CONCERN]),
            doc_reviewer_turn(
                DocReview(findings=[doc_finding("important", IMPORTANT)]), seen
            ),
            answer(declines("C1-1"), takes("D1-1")),
            reviewer_turn([], verdict="passed"),
            doc_reviewer_turn(),
        ]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-158.
    assert isinstance(outcome, SettledPlan)
    assert len(roles.prompts_of(DOC_REVIEWER)) == 2
    # TR-58: the review diff is the planner's edits to the specs, without its test
    # files.
    [first_copy, *_] = seen.copies
    changed = run_git("diff", "HEAD", "--name-only", cwd=first_copy)
    assert changed == "docs/functional-spec.md"
    # TR-58: the second review gets the doc reviewer's own findings from the first.
    assert IMPORTANT in roles.prompts_of(DOC_REVIEWER)[1]
    # TR-59.
    assert all(options.resume is None for options in roles.options_of(DOC_REVIEWER))
    # FR-159.
    assert IMPORTANT in roles.prompts_of(PLANNER)[1]


def test_planner_gets_the_doc_reviewers_nits_and_not_its_pre_existing_findings(
    remote: Path, tmp_path: Path
) -> None:
    review = DocReview(
        findings=[doc_finding("nit", NIT), doc_finding("pre_existing", OLD)]
    )
    roles = ScriptedQuery(
        [
            first_plan(),
            reviewer_turn([CONCERN]),
            doc_reviewer_turn(review),
            answer(declines("C1-1"), takes("D1-1")),
            reviewer_turn([], verdict="passed"),
            doc_reviewer_turn(),
        ]
    )

    plan(roles, remote, tmp_path / "home")

    # FR-159.
    assert NIT in roles.prompts_of(PLANNER)[1]
    assert OLD not in roles.prompts_of(PLANNER)[1]


def test_planner_gets_the_doc_reviewers_findings_to_check(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            first_plan(),
            reviewer_turn([CONCERN]),
            doc_reviewer_turn(DocReview(to_check=[doc_to_check(TO_CHECK)])),
            answer(declines("C1-1"), takes("D1-1")),
            reviewer_turn([], verdict="passed"),
            doc_reviewer_turn(),
        ]
    )

    plan(roles, remote, tmp_path / "home")

    # FR-159.
    assert TO_CHECK in roles.prompts_of(PLANNER)[1]


def test_doc_finding_with_no_concern_still_gets_a_second_review(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            first_plan(),
            reviewer_turn([]),
            doc_reviewer_turn(
                DocReview(findings=[doc_finding("important", IMPORTANT)])
            ),
            answer(takes("D1-1")),
            reviewer_turn([], verdict="passed"),
            doc_reviewer_turn(),
        ]
    )

    outcome = plan(roles, remote, tmp_path / "home")

    # FR-342-1: a plan settles with no second review only when the planner also gets
    # no finding from the doc reviewer.
    assert isinstance(outcome, SettledPlan)
    assert len(roles.prompts_of(PLAN_REVIEWER)) == 2
    assert IMPORTANT in roles.prompts_of(PLANNER)[1]
