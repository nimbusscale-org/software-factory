"""Tests of how an eval case of the planner or the plan reviewer gives the role the
PR's issue and the planner's changes."""

from typing import TYPE_CHECKING

import pytest

from software_factory.evals.case import load_case
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.test_eval_run import FakeJudges
from software_factory.evals.test_plan_reviewer_role_run import (
    review_diff,
    reviewer_turn,
)
from software_factory.evals.test_planning_role_runs import (
    BLUEPRINT,
    ISSUE_NUMBER,
    SPEC,
    planning_case,
    run_case,
)
from software_factory.loop.conftest import SeenReviewCopies
from software_factory.loop.plan_messages import first_review_message
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.planner import PullRequestIssue

if TYPE_CHECKING:
    from pathlib import Path


def test_planning_case_with_an_issue_number_and_no_issue_is_refused(
    tmp_path: Path,
) -> None:
    folder = planning_case(
        tmp_path,
        {
            "name": "planner",
            "runs": 1,
            "blueprint": BLUEPRINT,
            "issue_number": ISSUE_NUMBER,
        },
        issue=False,
    )

    # TR-47: a case can't give the role the issue's number without its body.
    with pytest.raises(EvalCaseError, match="issue_number"):
        load_case(folder)


def test_plan_reviewer_gets_a_file_the_planner_deleted_as_deleted(
    tmp_path: Path,
) -> None:
    folder = planning_case(
        tmp_path,
        {
            "name": "plan-reviewer",
            "runs": 1,
            "blueprint": BLUEPRINT,
            "issue_number": ISSUE_NUMBER,
        },
    )
    script = folder / "place-files.sh"
    with script.open("a", encoding="utf-8") as file:
        file.write(f"rm {SPEC}\n")
    case = load_case(folder)
    seen = SeenReviewCopies(tmp_path / "seen")
    roles = ScriptedQuery([reviewer_turn(seen)])

    record = run_case(case, roles, FakeJudges({"settles": ["pass"] * 3}), tmp_path)

    assert record.role_error is None
    [call] = roles.calls
    issue = PullRequestIssue(
        number=ISSUE_NUMBER, body=(folder / "issue.md").read_text(encoding="utf-8")
    )
    diff = review_diff(case, tmp_path)
    # TR-47: the plan reviewer's message and copy show a file the planner deleted as
    # deleted.
    assert "deleted file mode 100644\nindex" in diff
    assert call.prompt == first_review_message(issue, BLUEPRINT, diff)
    [copy] = seen.copies
    assert not (copy / SPEC).exists()


def test_planning_case_whose_script_leaves_no_main_is_refused(tmp_path: Path) -> None:
    folder = planning_case(
        tmp_path,
        {
            "name": "plan-reviewer",
            "runs": 1,
            "blueprint": BLUEPRINT,
            "issue_number": ISSUE_NUMBER,
        },
    )
    script = folder / "place-files.sh"
    with script.open("a", encoding="utf-8") as file:
        file.write("git branch -q -m main master\n")
    case = load_case(folder)
    roles = ScriptedQuery([])

    # Bug: a case whose repo had no `main` counted as a failed role run, not a broken
    # eval case.
    with pytest.raises(EvalCaseError, match="no main"):
        run_case(case, roles, FakeJudges({}), tmp_path)
    assert roles.calls == []
