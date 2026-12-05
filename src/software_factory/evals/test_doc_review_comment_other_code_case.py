"""Tests of the eval case for comments that state a fact about other code."""

from pathlib import Path

from software_factory.evals.case import load_case

REPO_ROOT = Path(__file__).parents[3]
CASE = REPO_ROOT / "evals" / "cases" / "doc-review-comment-other-code"


def test_the_other_code_comment_eval_case_loads_and_is_core() -> None:
    case = load_case(CASE)

    # TD-50: role runs of the doc reviewer, with a grader for each of the two planted
    # comments, the true one and the false one.
    assert case.role is not None
    assert case.role.role_name == "doc-reviewer"
    assert len(case.role.graders) >= 2
    # TR-48: a core eval case, which a core eval run picks.
    assert case.tier == "core"
