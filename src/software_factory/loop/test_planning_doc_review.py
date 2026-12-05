import asyncio
import json
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.loop.conftest import (
    SeenReviewCopies,
    doc_finding,
    push_files,
    push_files_to,
)
from software_factory.loop.planning import (
    BlueprintReady,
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
from software_factory.roles.planner import PLANNER, PullRequestIssue
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

HEAD_BRANCH = "blueprint-tile-cache"
BLUEPRINT = "docs/blueprints/tile-cache.md"
DRAFT_LINE = "Cache each map tile. How long a tile stays is open."
DRAFT = f"# The tile cache\n\n{DRAFT_LINE}\n"
FINISHED_LINE = "A tile stays in the cache for a day."
FINISHED = f"{DRAFT}\n{FINISHED_LINE}\n"
ANSWERED = FINISHED + "\nThe cache drops a tile the map no longer shows.\n"
# A file merged into the base branch after the PR's head branch branched off it.
LATER_ON_BASE = "docs/later.md"
LATER_TEXT = "Merged after the blueprint's branch began.\n"
ISSUE = PullRequestIssue(
    number=4420, body="Cache each map tile the board draws, so it loads once."
)

PLANNER_SESSION = "planner-session"
REVIEWER_SESSION = "plan-reviewer-session"

HOW_LONG: dict[str, JsonValue] = {
    "about": "How long a tile stays is open.",
    "unclear": "How long a tile stays in the cache.",
    "decision": "A day, as long as the map keeps its data.",
}
DOC_IMPORTANT = "The new spec item says 'should' where the standards ask for 'shall'."
DOC_NIT = "The blueprint's second phase has a heading in title case."
OTHER_DOC_NIT = "The blueprint's intro runs two ideas into one sentence."
DOC_PRE_EXISTING = "An older spec item cites an ID that no item has."


@pytest.fixture
def pull_request_remote(author: Path, remote: Path) -> Path:
    """The remote, with the PR's head branch holding the draft blueprint, and a later
    commit on the base branch."""
    run_git("switch", "--quiet", "--create", HEAD_BRANCH, cwd=author)
    push_files_to(author, {BLUEPRINT: DRAFT}, HEAD_BRANCH)
    run_git("switch", "--quiet", "main", cwd=author)
    push_files(author, {LATER_ON_BASE: LATER_TEXT})
    return remote


def finished(
    decisions: Sequence[JsonValue], answers: Sequence[JsonValue] = ()
) -> dict[str, JsonValue]:
    return {
        "status": "finished",
        "reason": "",
        "questions": [],
        "blueprint": {"decisions": list(decisions)},
        "answers": list(answers),
    }


def answer(finding_id: str, *, taken: bool, reason: str = "") -> JsonValue:
    return {"finding_id": finding_id, "taken": taken, "reason": reason}


def review(verdict: str | None = None) -> dict[str, JsonValue]:
    """A plan review with no finding."""
    return {
        "status": "done",
        "reason": "",
        "findings": [],
        "verdict": verdict,
        "to_owner_reason": None,
    }


def doc_review(findings: Sequence[JsonValue] = ()) -> dict[str, JsonValue]:
    return {
        "status": "done",
        "reason": f"{len(findings)} findings, and 0 dropped.",
        "findings": list(findings),
        "mismatches": [],
        "to_check": [],
        "questions": [],
        "dropped": [],
    }


def planner_turn(
    result: dict[str, JsonValue], blueprint: str | None = None
) -> RoleTurn:
    """The planner writes `blueprint` over the blueprint, and hands back `result`."""

    def play(cwd: Path) -> list[RawMessage]:
        if blueprint is not None:
            (cwd / BLUEPRINT).write_text(blueprint, encoding="utf-8")
        return [result_message(structured_output=result, session_id=PLANNER_SESSION)]

    return RoleTurn(PLANNER, play)


def reviewer_turn(result: dict[str, JsonValue]) -> RoleTurn:
    def play(_: Path) -> list[RawMessage]:
        return [result_message(structured_output=result, session_id=REVIEWER_SESSION)]

    return RoleTurn(PLAN_REVIEWER, play)


def doc_turn(
    result: dict[str, JsonValue], seen: SeenReviewCopies | None = None
) -> RoleTurn:
    """The doc reviewer keeps a copy of its review copy in `seen`, and hands back
    `result`."""

    def play(cwd: Path) -> list[RawMessage]:
        if seen is not None:
            seen.keep(cwd, "doc-review")
        return [result_message(structured_output=result, session_id=str(cwd))]

    return RoleTurn(DOC_REVIEWER, play)


def plan(
    roles: ScriptedQuery, remote: Path, home: Path, planning_list: Path | None = None
) -> PlanningOutcome:
    context = PlanningContext(
        remote=Remote(str(remote)),
        head_branch=HEAD_BRANCH,
        base_branch="main",
        blueprint=BLUEPRINT,
        issue=ISSUE,
        settings=project_settings(None),
        runner=RoleRunner(roles),
        role_users=FAKE_ROLE_USERS,
        issue_tool=fake_issue_tool(()),
        pull_request_tool=fake_pull_request_tool(()),
        home=home,
        planning_list=planning_list,
    )
    return asyncio.run(plan_blueprint(context))


def test_doc_reviewer_reviews_the_prs_changes_with_the_plan_reviewer(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    seen = SeenReviewCopies(tmp_path / "seen")
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review()),
            doc_turn(doc_review(), seen=seen),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-9.
    [message] = roles.prompts_of(DOC_REVIEWER)
    assert len(roles.prompts_of(PLAN_REVIEWER)) == 1
    # TR-406-3: the issue's number and body.
    assert str(ISSUE.number) in message
    assert ISSUE.body in message
    # TR-406-3: the docs on the PR's head branch with the planner's changes.
    [copy] = seen.copies
    assert (copy / BLUEPRINT).read_text(encoding="utf-8") == FINISHED
    assert not (copy / LATER_ON_BASE).exists()
    # TR-406-3: its review diff is the PR's changes since its head branch branched
    # off its base branch, with the planner's changes.
    diff = run_git("diff", "HEAD", cwd=copy)
    assert DRAFT_LINE in diff
    assert FINISHED_LINE in diff
    assert LATER_TEXT.strip() not in diff
    # FR-406-16.
    assert isinstance(outcome, BlueprintReady)
    assert len(roles.prompts_of(PLANNER)) == 1


def test_doc_reviewers_nits_alone_dont_send_the_blueprint_back_to_the_planner(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review()),
            doc_turn(
                doc_review(
                    [doc_finding("nit", DOC_NIT), doc_finding("nit", OTHER_DOC_NIT)]
                )
            ),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-16.
    assert isinstance(outcome, BlueprintReady)
    assert len(roles.prompts_of(PLANNER)) == 1
    assert len(roles.prompts_of(DOC_REVIEWER)) == 1
    # FR-406-34: the loop hands back each finding the planner didn't get, for the
    # comment.
    assert len(outcome.not_given) == 2
    assert DOC_NIT in outcome.not_given[0].text
    assert OTHER_DOC_NIT in outcome.not_given[1].text
    assert {n.reviewer for n in outcome.not_given} == {DOC_REVIEWER}


def test_planner_gets_the_doc_reviewers_findings_but_its_pre_existing_ones(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    seen = SeenReviewCopies(tmp_path / "seen")
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review()),
            doc_turn(
                doc_review(
                    [
                        doc_finding("important", DOC_IMPORTANT),
                        doc_finding("nit", DOC_NIT),
                        doc_finding("pre_existing", DOC_PRE_EXISTING),
                    ]
                )
            ),
            planner_turn(
                finished(
                    [HOW_LONG],
                    [answer("D1-1", taken=True), answer("D1-2", taken=False)],
                ),
                blueprint=ANSWERED,
            ),
            reviewer_turn(review(verdict="passed")),
            doc_turn(doc_review(), seen=seen),
        ]
    )

    outcome = plan(roles, pull_request_remote, tmp_path / "home")

    # FR-406-11: the doc reviewer's findings go to the planner with IDs of their own.
    given = roles.prompts_of(PLANNER)[1]
    assert DOC_IMPORTANT in given
    assert DOC_NIT in given
    assert "D1-1" in given
    assert "D1-2" in given
    assert DOC_PRE_EXISTING not in given
    # FR-406-13.
    doc_reviews = roles.prompts_of(DOC_REVIEWER)
    assert len(doc_reviews) == 2
    plan_reviews = roles.prompts_of(PLAN_REVIEWER)
    assert len(plan_reviews) == 2
    # TR-406-4.
    assert roles.options_of(DOC_REVIEWER)[1].resume is None
    # TR-406-3: its own findings from its first review, and the docs with the
    # planner's changes since.
    assert DOC_IMPORTANT in doc_reviews[1]
    [copy] = seen.copies
    assert (copy / BLUEPRINT).read_text(encoding="utf-8") == ANSWERED
    # TR-406-2: the plan reviewer gets the planner's answers to its own findings
    # only.
    assert DOC_IMPORTANT not in plan_reviews[1]
    # FR-406-17.
    assert isinstance(outcome, BlueprintReady)
    # FR-406-22.
    [declined] = outcome.declined
    assert declined.reviewer == DOC_REVIEWER
    assert declined.finding_id == "D1-2"
    assert DOC_NIT in declined.text
    # FR-406-34.
    [not_given] = outcome.not_given
    assert not_given.reviewer == DOC_REVIEWER
    assert DOC_PRE_EXISTING in not_given.text


def test_run_folder_keeps_each_result_the_doc_reviewer_hands_back(
    pull_request_remote: Path, tmp_path: Path
) -> None:
    first_doc_review = doc_review([doc_finding("important", DOC_IMPORTANT)])
    second_doc_review = doc_review([doc_finding("nit", DOC_NIT)])
    roles = ScriptedQuery(
        [
            planner_turn(finished([HOW_LONG]), blueprint=FINISHED),
            reviewer_turn(review()),
            doc_turn(first_doc_review),
            planner_turn(finished([HOW_LONG], [answer("D1-1", taken=True)])),
            reviewer_turn(review(verdict="passed")),
            doc_turn(second_doc_review),
        ]
    )
    planning_list = tmp_path / "planning.jsonl"

    plan(roles, pull_request_remote, tmp_path / "home", planning_list)

    # FR-406-27.
    lines = planning_list.read_text(encoding="utf-8").splitlines()
    entries = [json.loads(line) for line in lines]
    doc_results = [e["result"] for e in entries if e["role"] == DOC_REVIEWER]
    assert doc_results == [first_doc_review, second_doc_review]
    assert [e["role"] for e in entries].count(PLANNER) == 2
    assert [e["role"] for e in entries].count(PLAN_REVIEWER) == 2
