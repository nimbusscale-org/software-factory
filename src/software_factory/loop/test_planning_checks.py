import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.loop.conftest import (
    DocReview,
    SeenReviewCopies,
    doc_finding,
    doc_reviewer_turn,
    push_files,
    push_files_to,
)
from software_factory.loop.planning import (
    PlannerQuestions,
    PlanningContext,
    PlanningOutcome,
    plan_blueprint,
)
from software_factory.loop.settings import project_settings
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PLANNER
from software_factory.roles.run import RoleFailedError, RoleRunner

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

HEAD_BRANCH = "blueprint-routes"
BLUEPRINT = "docs/blueprints/routes.md"
DRAFT = "# Routes\n\nHow a route is drawn is open.\n"
FINISHED = DRAFT + "\nA route is drawn as a line.\n"
NEW_SPEC = "docs/routes-spec.md"
NEW_SPEC_TEXT = "Routes are lines.\n"
LATER_ON_BASE = "docs/later.md"
IMPORTANT = "The blueprint draws routes the issue doesn't ask for."


@pytest.fixture
def pull_request_remote(author: Path, remote: Path) -> Path:
    """The remote, with the PR's head branch holding the draft blueprint, and a later
    commit on the base branch."""
    run_git("switch", "--quiet", "--create", HEAD_BRANCH, cwd=author)
    push_files_to(author, {BLUEPRINT: DRAFT}, HEAD_BRANCH)
    run_git("switch", "--quiet", "main", cwd=author)
    push_files(author, {LATER_ON_BASE: "Merged later.\n"})
    return remote


def finished(answers: Sequence[JsonValue] = ()) -> dict[str, JsonValue]:
    return {
        "status": "finished",
        "reason": "",
        "questions": [],
        "blueprint": {"decisions": []},
        "answers": list(answers),
    }


def questions(answers: Sequence[JsonValue] = ()) -> dict[str, JsonValue]:
    return {
        "status": "questions",
        "reason": "",
        "questions": ["Which map draws the routes?"],
        "blueprint": None,
        "answers": list(answers),
    }


def answer(finding_id: str, *, taken: bool, reason: str = "") -> JsonValue:
    return {"finding_id": finding_id, "taken": taken, "reason": reason}


def review(
    findings: Sequence[JsonValue] = (), verdict: str | None = None
) -> dict[str, JsonValue]:
    return {
        "status": "done",
        "reason": "",
        "findings": list(findings),
        "verdict": verdict,
        "to_owner_reason": None,
    }


IMPORTANT_FINDING: JsonValue = {
    "problem": IMPORTANT,
    "reasons": "The issue asks only for the map.",
    "suggested_approach": None,
    "mark": "important",
}


def planner_turn(
    result: dict[str, JsonValue], change: Callable[[Path], object] | None = None
) -> RoleTurn:
    def play(cwd: Path) -> list[RawMessage]:
        if change is not None:
            change(cwd)
        return [result_message(structured_output=result)]

    return RoleTurn(PLANNER, play)


def reviewer_turn(
    result: dict[str, JsonValue], seen: SeenReviewCopies | None = None
) -> RoleTurn:
    def play(cwd: Path) -> list[RawMessage]:
        if seen is not None:
            seen.keep(cwd, "plan-review")
        return [result_message(structured_output=result)]

    return RoleTurn(PLAN_REVIEWER, play)


def plan(roles: ScriptedQuery, remote: Path, home: Path) -> PlanningOutcome:
    context = PlanningContext(
        remote=Remote(str(remote)),
        head_branch=HEAD_BRANCH,
        base_branch="main",
        blueprint=BLUEPRINT,
        issue=None,
        settings=project_settings(None),
        runner=RoleRunner(roles),
        role_users=FAKE_ROLE_USERS,
        issue_tool=fake_issue_tool(()),
        pull_request_tool=fake_pull_request_tool(()),
        home=home,
    )
    return asyncio.run(plan_blueprint(context))


def test_planner_answer_that_both_takes_and_declines_a_finding_aborts_its_job(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    answers = [
        answer("P1-1", taken=True),
        answer("P1-1", taken=False, reason="The issue asks for routes."),
    ]
    roles = ScriptedQuery(
        [
            planner_turn(finished()),
            reviewer_turn(review([IMPORTANT_FINDING])),
            doc_reviewer_turn(),
            planner_turn(finished(answers)),
        ]
    )

    with pytest.raises(RoleFailedError) as error:
        plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-12: an answer takes or declines each finding once. FR-406-24.
    assert "P1-1 more than once" in str(error.value)
    assert len(roles.prompts_of(PLAN_REVIEWER)) == 1


def test_second_review_that_gives_no_verdict_aborts_the_plan_reviewers_job(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(finished()),
            reviewer_turn(review([IMPORTANT_FINDING])),
            doc_reviewer_turn(),
            planner_turn(finished([answer("P1-1", taken=True)])),
            reviewer_turn(review()),
            doc_reviewer_turn(),
        ]
    )

    # FR-406-14, FR-406-24.
    with pytest.raises(RoleFailedError, match="no verdict in its second review"):
        plan(roles, pull_request_remote, tmp_path / "home")


def test_planner_copy_holds_only_the_head_branch(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    seen = SeenReviewCopies(tmp_path / "seen")
    roles = ScriptedQuery(
        [planner_turn(questions(), lambda cwd: seen.keep(cwd, "plan"))]
    )

    plan(roles, pull_request_remote, tmp_path / "home")

    [copy] = seen.copies
    branches = run_git("branch", "--all", "--format=%(refname)", cwd=copy)
    # TR-406-1.
    assert branches.splitlines() == [
        f"refs/heads/{HEAD_BRANCH}",
        f"refs/remotes/origin/{HEAD_BRANCH}",
    ]


def test_plan_reviewer_copy_and_diff_hold_a_file_the_planner_adds_and_one_it_deletes(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    def finish(cwd: Path) -> None:
        (cwd / BLUEPRINT).write_text(FINISHED, encoding="utf-8")
        (cwd / NEW_SPEC).write_text(NEW_SPEC_TEXT, encoding="utf-8")
        (cwd / "README.md").unlink()

    def keep_only_the_blueprint(cwd: Path) -> None:
        (cwd / NEW_SPEC).unlink()
        (cwd / "README.md").write_text("Example repo\n", encoding="utf-8")

    seen = SeenReviewCopies(tmp_path / "seen")
    doc_seen = SeenReviewCopies(tmp_path / "doc-seen")
    roles = ScriptedQuery(
        [
            planner_turn(finished(), finish),
            reviewer_turn(review([IMPORTANT_FINDING]), seen),
            doc_reviewer_turn(seen=doc_seen),
            planner_turn(
                finished([answer("P1-1", taken=True)]), keep_only_the_blueprint
            ),
            reviewer_turn(review(verdict="passed"), seen),
            doc_reviewer_turn(seen=doc_seen),
        ]
    )

    plan(roles, pull_request_remote, tmp_path / "home")

    first_message, second_message = roles.prompts_of(PLAN_REVIEWER)
    first_copy, second_copy = seen.copies
    # TR-406-2: the copy and the diff hold the planner's changes, with each file it
    # added or deleted.
    assert (first_copy / NEW_SPEC).read_text(encoding="utf-8") == NEW_SPEC_TEXT
    assert not (first_copy / "README.md").exists()
    assert NEW_SPEC_TEXT.strip() in first_message
    assert "-Example repo" in first_message
    # TR-406-2: the second review's copy and diff hold the planner's changes as they
    # stand, with none it undid.
    assert not (second_copy / NEW_SPEC).exists()
    assert (second_copy / "README.md").exists()
    assert NEW_SPEC_TEXT.strip() not in second_message
    assert "A route is drawn as a line." in second_message
    # FR-406-5: the planner's changes aren't committed, so `git show` gives each file
    # as the head branch holds it before them.
    shown = run_git("show", f"HEAD:{BLUEPRINT}", cwd=first_copy)
    assert shown == DRAFT.rstrip("\n")
    # TR-406-3: each of the doc reviewer's review copies holds the planner's changes
    # as they stand, with each file it added or deleted.
    first_doc_copy, second_doc_copy = doc_seen.copies
    assert (first_doc_copy / NEW_SPEC).read_text(encoding="utf-8") == NEW_SPEC_TEXT
    assert not (first_doc_copy / "README.md").exists()
    assert not (second_doc_copy / NEW_SPEC).exists()
    assert (second_doc_copy / "README.md").exists()
    assert "A route is drawn as a line." in run_git("diff", "HEAD", cwd=second_doc_copy)


def test_planner_questions_in_answer_to_findings_keep_each_finding_it_declined(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    reason = "The issue asks for routes on every map."
    roles = ScriptedQuery(
        [
            planner_turn(finished()),
            reviewer_turn(review([IMPORTANT_FINDING])),
            doc_reviewer_turn(),
            planner_turn(questions([answer("P1-1", taken=False, reason=reason)])),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    assert isinstance(outcome, PlannerQuestions)
    # FR-406-22.
    [declined] = outcome.declined
    assert IMPORTANT in declined.text
    assert declined.reason == reason


def test_planner_questions_in_answer_to_findings_keep_each_finding_it_didnt_get(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    pre_existing = "An older spec item cites an ID that no item has."
    roles = ScriptedQuery(
        [
            planner_turn(finished()),
            reviewer_turn(review([IMPORTANT_FINDING])),
            doc_reviewer_turn(
                DocReview(findings=[doc_finding("pre_existing", pre_existing)])
            ),
            planner_turn(questions()),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    assert isinstance(outcome, PlannerQuestions)
    # FR-406-11.
    assert pre_existing not in roles.prompts_of(PLANNER)[1]
    # FR-406-34.
    [not_given] = outcome.not_given
    assert not_given.reviewer == DOC_REVIEWER
    assert pre_existing in not_given.text


def test_plan_reviewer_copy_keeps_the_mode_of_each_file_the_planner_changes(
    author: Path, pull_request_remote: Path, tmp_path: Path
) -> None:
    script = "tools/draw-routes.sh"
    run_git("switch", "--quiet", HEAD_BRANCH, cwd=author)
    (author / "tools").mkdir()
    (author / script).write_text("#!/bin/sh\n", encoding="utf-8")
    (author / script).chmod(0o755)
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", "Add the script", cwd=author)
    run_git("push", "--quiet", "origin", HEAD_BRANCH, cwd=author)

    def finish(cwd: Path) -> None:
        (cwd / script).write_text("#!/bin/sh\necho routes\n", encoding="utf-8")
        (cwd / "docs/latest.md").symlink_to("blueprints/routes.md")

    seen = SeenReviewCopies(tmp_path / "seen")
    doc_seen = SeenReviewCopies(tmp_path / "doc-seen")
    roles = ScriptedQuery(
        [
            planner_turn(finished(), finish),
            reviewer_turn(review(), seen),
            doc_reviewer_turn(seen=doc_seen),
        ]
    )

    plan(roles, pull_request_remote, tmp_path / "home")

    [message] = roles.prompts_of(PLAN_REVIEWER)
    [copy] = seen.copies
    # TR-406-2: the copy holds the planner's changes and no other, so a file keeps its
    # mode, and a symlink stays a symlink.
    assert (copy / script).stat().st_mode & 0o111
    assert (copy / "docs/latest.md").is_symlink()
    assert "old mode" not in message
    assert "new file mode 120000" in message
    # TR-406-3: so does the doc reviewer's review copy.
    [doc_copy] = doc_seen.copies
    assert (doc_copy / script).stat().st_mode & 0o111
    assert (doc_copy / "docs/latest.md").is_symlink()
    assert "echo routes" in (doc_copy / script).read_text(encoding="utf-8")


def test_doc_reviewer_copy_holds_a_binary_file_the_planner_adds_last(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    # Bytes that aren't UTF-8, with no newline at the end.
    image = bytes(range(256)) * 4

    def finish(cwd: Path) -> None:
        (cwd / BLUEPRINT).write_text(FINISHED, encoding="utf-8")
        # Its path sorts after every other changed file's, so its patch comes last.
        (cwd / "docs/zz-route.png").write_bytes(image)

    doc_seen = SeenReviewCopies(tmp_path / "doc-seen")
    roles = ScriptedQuery(
        [
            planner_turn(finished(), finish),
            reviewer_turn(review()),
            doc_reviewer_turn(seen=doc_seen),
        ]
    )

    plan(roles, pull_request_remote, tmp_path / "home")

    [doc_copy] = doc_seen.copies
    # Bug: the doc reviewer's commit left out a binary file whose patch came last.
    assert (doc_copy / "docs/zz-route.png").read_bytes() == image
    assert (doc_copy / BLUEPRINT).read_text(encoding="utf-8") == FINISHED
