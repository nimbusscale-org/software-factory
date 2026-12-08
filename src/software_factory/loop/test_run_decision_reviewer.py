"""Tests of the function that runs the decision reviewer on the disagreements and
decisions the implementer lists."""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.conftest import commit_file, run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.review_copy import ReviewDiff
from software_factory.loop.conftest import SeenReviewCopies
from software_factory.loop.decision_review import run_decision_reviewer
from software_factory.loop.messages import ReviewedWork, TaskIssue
from software_factory.loop.reviewers import Review, ReviewContext
from software_factory.roles.decision_reviewer import (
    DECISION_REVIEWER,
    DecisionReviewerResult,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.implementer import Decision, DocCodeDisagreement
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import Callable

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage

ISSUE_BODY = "## Why\n\nThe game needs tiles.\n"
ACCEPTANCE_FILE = "tests/test_tiles.py"
PASSING_MAKEFILE = "setup:\n\t@true\n\ncheck:\n\t@true\n\ntest:\n\t@true\n"

DISAGREEMENT = DocCodeDisagreement(
    item_id="FR-12",
    code="`deal` in src/tiles.py",
    disagreement="FR-12 says each player gets 7 tiles, and `deal` hands out 9.",
)
DECISION = Decision(
    text="Each player gets a hand of tiles.",
    unclear="The issue doesn't say what happens when the bag runs out.",
    decision="A player whose hand can't be filled plays with fewer tiles.",
)

FINDING: JsonValue = {
    "file": "src/tiles.py",
    "line": 3,
    "label": "F6",
    "label_reason": "The work's own decision changes what FR-12 settles.",
    "mark": "important",
    "problem": "`deal` hands out 9 tiles, and FR-12 settles 7.",
    "failure_case": "A player starts with 9 tiles, where the rules give 7.",
}
DROPPED: JsonValue = {
    "file": "src/tiles.py",
    "line": 5,
    "problem": "A hand that can't be filled breaks FR-12.",
    "label": "F6",
    "dropped_as": "false_claim",
    "reason": "FR-12 says nothing about a bag that runs out.",
}


def decision_reviewer_turn(
    findings: list[JsonValue],
    dropped: list[JsonValue],
    look: Callable[[Path], None] | None = None,
) -> RoleTurn:
    """The decision reviewer hands back `findings` and `dropped`.

    `look` is called with the review copy, while the decision reviewer runs in it.
    """

    def turn(cwd: Path) -> list[RawMessage]:
        if look is not None:
            look(cwd)
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each disagreement and decision.",
            "findings": findings,
            "dropped": dropped,
        }
        return [result_message(structured_output=result)]

    return RoleTurn(DECISION_REVIEWER, turn)


def project(tmp_path: Path) -> tuple[Path, ReviewDiff]:
    """A repo of the workflow's own, with a review diff that changes the code."""
    repo = tmp_path / "repo"
    repo.mkdir()
    run_git("init", "--quiet", cwd=repo)
    (repo / "src").mkdir()
    commit_file(repo, "Makefile", PASSING_MAKEFILE)
    start = commit_file(repo, "src/tiles.py", "HAND = 7\n")
    end = commit_file(repo, "src/tiles.py", "HAND = 9\n")
    return repo, ReviewDiff(start=start, end=end)


def review(roles: ScriptedQuery, repo: Path, diff: ReviewDiff) -> Review:
    review_context = ReviewContext(
        RoleRunner(roles),
        repo,
        diff,
        factory_config().settings.turn_budgets,
        FAKE_ROLE_USERS,
        has_parent_issue=False,
    )
    return asyncio.run(
        run_decision_reviewer(
            review_context,
            ReviewedWork(TaskIssue(ISSUE_BODY, number=7), (ACCEPTANCE_FILE,)),
            [DISAGREEMENT],
            [DECISION],
            fake_issue_tool([]),
        )
    )


def test_decision_reviewer_gets_the_issue_and_each_listed_item(
    tmp_path: Path,
) -> None:
    repo, diff = project(tmp_path)
    roles = ScriptedQuery([decision_reviewer_turn([], [])])

    review(roles, repo, diff)

    [prompt] = roles.prompts_of(DECISION_REVIEWER)
    # TR-590-1: what TR-21 gives the doc reviewer.
    assert "issue #7" in prompt
    assert "The game needs tiles." in prompt
    assert ACCEPTANCE_FILE in prompt
    # TR-590-1: the text the implementer's last result gives for each disagreement
    # and each decision.
    assert DISAGREEMENT.item_id in prompt
    assert DISAGREEMENT.code in prompt
    assert DISAGREEMENT.disagreement in prompt
    assert DECISION.text in prompt
    assert DECISION.unclear in prompt
    assert DECISION.decision in prompt


def test_review_copy_holds_the_code_before_the_diff_with_the_diff_added(
    tmp_path: Path,
) -> None:
    repo, diff = project(tmp_path)
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [decision_reviewer_turn([], [], lambda cwd: seen.keep(cwd, "review"))]
    )

    review(roles, repo, diff)

    [kept] = seen.copies
    [options] = roles.options_of(DECISION_REVIEWER)
    # TR-590-1: a copy of its own, with no history of the run, which holds the code
    # before the run's changes, and the changes added.
    assert options.cwd is not None
    assert Path(options.cwd) != repo
    assert len(run_git("log", "--format=%H", cwd=kept).split()) == 1
    assert run_git("show", "HEAD:src/tiles.py", cwd=kept).strip() == "HAND = 7"
    assert run_git("diff", "HEAD", "--name-only", cwd=kept).split() == ["src/tiles.py"]
    assert (kept / "src/tiles.py").read_text() == "HAND = 9\n"


def test_decision_reviewer_reads_issues_and_changes_nothing(tmp_path: Path) -> None:
    repo, diff = project(tmp_path)
    roles = ScriptedQuery([decision_reviewer_turn([], [])])

    review(roles, repo, diff)

    [options] = roles.options_of(DECISION_REVIEWER)
    tools = set(options.tools or [])
    # TR-590-1, TD-590-1: the project's issues, through the issue tool.
    assert "mcp__workflow__read_issue" in options.allowed_tools
    # TR-590-1: no tool that edits, and nothing from outside the repo but the issues.
    assert not {"Edit", "Write", "NotebookEdit", "WebSearch", "WebFetch"} & tools
    # TR-590-1: its shell runs only set commands, as the doc reviewer's does.
    assert "Bash" not in options.allowed_tools
    assert "Bash(git diff:*)" in options.allowed_tools


def test_review_hands_back_marked_findings_and_dropped_candidates(
    tmp_path: Path,
) -> None:
    repo, diff = project(tmp_path)
    roles = ScriptedQuery([decision_reviewer_turn([FINDING], [DROPPED])])

    handed_back = review(roles, repo, diff)

    [finding] = handed_back.findings
    # FR-82: each finding keeps the label and the mark the decision reviewer gave it.
    assert finding.reviewer == DECISION_REVIEWER
    assert finding.label == "F6"
    assert finding.mark == "important"
    assert finding.file == "src/tiles.py"
    assert finding.line == 3
    # FR-84.
    assert isinstance(handed_back.result, DecisionReviewerResult)
    [dropped] = handed_back.result.dropped
    assert dropped.reason == "FR-12 says nothing about a bag that runs out."
