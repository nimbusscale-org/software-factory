import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.github.fake_github import (
    REPO,
    FakeGitHub,
    FakeIssue,
    FakePullRequest,
)
from software_factory.loop.conftest import doc_reviewer_turn, push_files
from software_factory.loop.planning import (
    BlueprintNotPassed,
    BlueprintReady,
    PlannerQuestions,
)
from software_factory.plan.plan import (
    Plan,
    PlanEndedError,
    PlanRequest,
    PlanServices,
    plan_pull_request,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.plan_reviewer import PLAN_REVIEWER
from software_factory.roles.planner import PLANNER
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

PR_NUMBER = 5
ISSUE_NUMBER = 7
ISSUE_BODY = "## Why\n\nThe map loads each tile again on every visit.\n"
HEAD_BRANCH = "blueprint-tile-cache"
BLUEPRINT = "docs/blueprints/tile-cache.md"
OTHER_BLUEPRINT = "docs/blueprints/tile-export.md"
DRAFT = "# The tile cache\n\nCache each map tile. How long a tile stays is open.\n"
FINISHED = DRAFT + "\nA tile stays in the cache for a day.\n"
SPEC = "docs/functional-spec.md"
SETUP_MAKEFILE = "setup:\n\t@true\n"

QUESTION = "Which store keeps the tiles: the disk or the browser's cache?"
TO_OWNER_REASON = "Whether the cache may grow past 1 GB is the owner's choice."
STOP_REASON = "The blueprint's file couldn't be read."
HOW_LONG: dict[str, JsonValue] = {
    "about": "How long a tile stays is open.",
    "unclear": "How long a tile stays in the cache.",
    "decision": "A day, as long as the map keeps its data.",
}


def open_pull_request(
    author: Path,
    head_files: Mapping[str, str],
    body: str = f"Closes #{ISSUE_NUMBER}\n\nA draft of the tile cache's blueprint.",
    closes: Sequence[int] = (ISSUE_NUMBER,),
) -> FakeGitHub:
    """Pushes a PR's head branch with `head_files`, and hands back a fake GitHub that
    holds the PR and its issue.

    The default branch gets another blueprint after the head branch branched off it.
    """
    push_files(author, {"Makefile": SETUP_MAKEFILE})
    run_git("switch", "--quiet", "--create", HEAD_BRANCH, cwd=author)
    push_head(author, head_files)
    run_git("switch", "--quiet", "main", cwd=author)
    push_files(author, {"docs/blueprints/later.md": "# Merged later\n"})
    issue = FakeIssue(number=ISSUE_NUMBER, title="Cache the tiles", body=ISSUE_BODY)
    pull_request = FakePullRequest(
        number=PR_NUMBER,
        base="main",
        head=HEAD_BRANCH,
        title="Draft the tile cache's blueprint",
        body=body,
        closes=list(closes),
    )
    return FakeGitHub(issues=[issue], pull_requests=[pull_request])


def push_head(author: Path, files: Mapping[str, str]) -> None:
    """Commits `files` on the head branch, and pushes it as GitHub keeps a PR's head."""
    for name, text in files.items():
        (author / name).parent.mkdir(parents=True, exist_ok=True)
        (author / name).write_text(text)
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", "Draft the blueprint", cwd=author)
    run_git("push", "--quiet", "origin", HEAD_BRANCH, cwd=author)
    run_git("push", "--quiet", "origin", f"HEAD:refs/pull/{PR_NUMBER}/head", cwd=author)


def start_plan(
    github: FakeGitHub, roles: ScriptedQuery, remote: Path, home: Path
) -> Plan:
    services = PlanServices(
        graphql=github,
        runner=RoleRunner(roles),
        remote=lambda repo: Remote(str(remote) if repo == REPO else ""),
        home=home,
        role_users=FAKE_ROLE_USERS,
    )
    request = PlanRequest(repo=REPO, pull_request_number=PR_NUMBER)
    return asyncio.run(plan_pull_request(request, services))


def planner_result(
    status: str,
    questions: Sequence[str] = (),
    answers: Sequence[JsonValue] = (),
    reason: str = "",
) -> dict[str, JsonValue]:
    return {
        "status": status,
        "reason": reason,
        "questions": list(questions),
        "blueprint": {"decisions": [HOW_LONG]} if status == "finished" else None,
        "answers": list(answers),
    }


def planner_turn(
    result: dict[str, JsonValue],
    blueprint: str | None = None,
    seen: list[str] | None = None,
) -> RoleTurn:
    """The planner keeps the blueprint as its copy holds it in `seen`, writes
    `blueprint` over it, and hands back `result`."""

    def play(cwd: Path) -> list[RawMessage]:
        if seen is not None:
            seen.append((cwd / BLUEPRINT).read_text(encoding="utf-8"))
        if blueprint is not None:
            (cwd / BLUEPRINT).write_text(blueprint, encoding="utf-8")
        return [result_message(structured_output=result, session_id="planner")]

    return RoleTurn(PLANNER, play)


def reviewer_turn(
    findings: Sequence[JsonValue] = (),
    verdict: str | None = None,
    to_owner_reason: str | None = None,
) -> RoleTurn:
    result: dict[str, JsonValue] = {
        "status": "done",
        "reason": "",
        "findings": list(findings),
        "verdict": verdict,
        "to_owner_reason": to_owner_reason,
    }
    return RoleTurn(
        PLAN_REVIEWER,
        lambda _: [result_message(structured_output=result, session_id="reviewer")],
    )


IMPORTANT: JsonValue = {
    "problem": "The blueprint adds an export command the issue doesn't ask for.",
    "reasons": "The issue asks only for the cache.",
    "suggested_approach": None,
    "mark": "important",
}


def test_planner_finishes_the_blueprint_the_pr_changes(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT, SPEC: "# Spec\n"})
    seen: list[str] = []
    roles = ScriptedQuery(
        [
            planner_turn(planner_result("finished"), blueprint=FINISHED, seen=seen),
            reviewer_turn(),
            # The doc reviewer reviews next to the plan reviewer, and finds nothing.
            doc_reviewer_turn(),
        ]
    )

    plan = start_plan(github, roles, remote, tmp_path / "home")

    # FR-406-1: the planner gets the one blueprint the PR changes, in a copy of the
    # PR's head branch.
    [message] = roles.prompts_of(PLANNER)
    assert BLUEPRINT in message
    assert "docs/blueprints/later.md" not in message
    assert seen == [DRAFT]
    assert isinstance(plan.outcome, BlueprintReady)
    # FR-406-25.
    assert "The blueprint is ready." in plan.printed()


@pytest.mark.parametrize(
    "first_line", [f"Closes #{ISSUE_NUMBER}", f"Part of #{ISSUE_NUMBER}"]
)
def test_planner_gets_the_issue_the_first_line_of_the_pr_names(
    author: Path, remote: Path, tmp_path: Path, first_line: str
) -> None:
    github = open_pull_request(
        author, {BLUEPRINT: DRAFT}, body=f"{first_line}\n\nA draft.", closes=()
    )
    roles = ScriptedQuery([planner_turn(planner_result("questions", [QUESTION]))])

    start_plan(github, roles, remote, tmp_path / "home")

    [message] = roles.prompts_of(PLANNER)
    # TD-406-5.
    assert f"#{ISSUE_NUMBER}" in message
    assert ISSUE_BODY.strip() in message


def test_planner_gets_no_issue_when_the_first_line_names_none(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(
        author, {BLUEPRINT: DRAFT}, body=f"A draft.\n\nCloses #{ISSUE_NUMBER}"
    )
    roles = ScriptedQuery([planner_turn(planner_result("questions", [QUESTION]))])

    start_plan(github, roles, remote, tmp_path / "home")

    [message] = roles.prompts_of(PLANNER)
    # TD-406-5.
    assert ISSUE_BODY.strip() not in message
    assert "names no issue" in message


def test_pr_that_changes_no_blueprint_ends_without_planning(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {SPEC: "# Spec\n"})
    roles = ScriptedQuery([planner_turn(planner_result("questions", [QUESTION]))])

    # FR-406-2. The blueprint merged into the base branch later isn't the PR's.
    with pytest.raises(PlanEndedError, match="blueprint"):
        start_plan(github, roles, remote, tmp_path / "home")

    assert roles.prompts_of(PLANNER) == []


def test_pr_that_changes_two_blueprints_ends_without_planning(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(
        author, {BLUEPRINT: DRAFT, OTHER_BLUEPRINT: "# The tile export\n"}
    )
    roles = ScriptedQuery([planner_turn(planner_result("questions", [QUESTION]))])

    with pytest.raises(PlanEndedError) as ended:
        start_plan(github, roles, remote, tmp_path / "home")

    # FR-406-2.
    assert roles.prompts_of(PLANNER) == []
    assert BLUEPRINT in str(ended.value)
    assert OTHER_BLUEPRINT in str(ended.value)


def test_setting_that_isnt_valid_ends_without_planning(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"software-factory.toml": "[turn_caps]\nplanner = 2.0\n"})
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    roles = ScriptedQuery([planner_turn(planner_result("questions", [QUESTION]))])

    # FR-406-31.
    with pytest.raises(PlanEndedError, match=r"turn_caps\.planner"):
        start_plan(github, roles, remote, tmp_path / "home")

    assert roles.prompts_of(PLANNER) == []


def test_settings_are_read_from_where_the_pr_branched_off(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(
        author,
        {BLUEPRINT: DRAFT, "software-factory.toml": "[turn_caps]\nplanner = 2.0\n"},
    )
    roles = ScriptedQuery([planner_turn(planner_result("questions", [QUESTION]))])

    plan = start_plan(github, roles, remote, tmp_path / "home")

    # FR-406-26, FR-99: the PR's own settings file isn't read.
    assert isinstance(plan.outcome, PlannerQuestions)


def test_planner_that_hands_back_no_result_ends_the_plan(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})

    def play(cwd: Path) -> list[RawMessage]:
        (cwd / BLUEPRINT).write_text(FINISHED, encoding="utf-8")
        return [result_message(subtype="error_max_turns", is_error=True)]

    roles = ScriptedQuery([RoleTurn(PLANNER, play)])

    # FR-406-24.
    with pytest.raises(PlanEndedError, match="turn cap"):
        start_plan(github, roles, remote, tmp_path / "home")


def test_planner_questions_say_why_the_blueprint_isnt_ready(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    roles = ScriptedQuery([planner_turn(planner_result("questions", [QUESTION]))])

    plan = start_plan(github, roles, remote, tmp_path / "home")

    assert isinstance(plan.outcome, PlannerQuestions)
    # FR-406-25.
    printed = plan.printed()
    assert "The blueprint isn't ready." in printed
    assert QUESTION in printed


def test_review_that_doesnt_pass_says_why_the_blueprint_isnt_ready(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = open_pull_request(author, {BLUEPRINT: DRAFT})
    taken: JsonValue = {"finding_id": "P1-1", "taken": True, "reason": ""}
    roles = ScriptedQuery(
        [
            planner_turn(planner_result("finished"), blueprint=FINISHED),
            reviewer_turn([IMPORTANT]),
            planner_turn(planner_result("finished", answers=[taken])),
            reviewer_turn(verdict="to_owner", to_owner_reason=TO_OWNER_REASON),
            # The doc reviewer reviews next to each of the plan reviewer's reviews,
            # and finds nothing.
            doc_reviewer_turn(),
            doc_reviewer_turn(),
        ]
    )

    plan = start_plan(github, roles, remote, tmp_path / "home")

    assert isinstance(plan.outcome, BlueprintNotPassed)
    # FR-406-25.
    printed = plan.printed()
    assert "The blueprint isn't ready." in printed
    assert TO_OWNER_REASON in printed
