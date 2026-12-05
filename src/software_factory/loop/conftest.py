import asyncio
import shutil
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import commit_file, run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.loop.run import RunRequest, Services, run
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.fake_agent_sdk import (
    AT_ONCE,
    RoleTurn,
    ScriptedQuery,
    Timing,
    result_message,
)
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from pydantic import JsonValue

    from software_factory.github.pull_request import PullRequest
    from software_factory.roles.fake_agent_sdk import RawMessage

ISSUE_NUMBER = 7
ISSUE_BODY = "## Why\n\nThe game needs tiles.\n"
STARTED = datetime(2026, 11, 24, 21, 30, 0, tzinfo=UTC)
RUN_BRANCH = "factory/issue-7-20261124-213000"
IMPLEMENTER_SESSION = "implementer-session"
FACTORY_VERSION = "0123456789ab"
RUN_FOLDER = "20261124T213000Z-example-org-example-repo-7"
# This repo's own factory plugin, so a run's doc check needs no SFE.
FACTORY_PLUGIN = Path(__file__).parents[3] / "plugin"


def fake_github() -> FakeGitHub:
    issue = FakeIssue(number=ISSUE_NUMBER, title="Add the tiles", body=ISSUE_BODY)
    return FakeGitHub(issues=[issue])


def implementer_turn(
    files: Mapping[str, str | None],
    commit_message: str,
    declined: Sequence[tuple[str, str]] = (),
    stopped: str | None = None,
) -> RoleTurn:
    """The implementer writes `files`, and hands back a result.

    `declined` holds the ID of each finding it declines, and the reason. `stopped` is
    the reason the implementer stopped, or None when it's done. A file whose text is
    None is deleted.
    """

    def turn(cwd: Path) -> list[RawMessage]:
        for name, text in files.items():
            if text is None:
                (cwd / name).unlink()
            else:
                (cwd / name).write_text(text)
        result: dict[str, JsonValue] = {
            "status": "done" if stopped is None else "stopped",
            "reason": "`make check` passed." if stopped is None else stopped,
            "summary": "Adds the tiles.",
            "declined": [
                {"finding_id": finding_id, "reason": reason}
                for finding_id, reason in declined
            ],
            "disagreements": [],
            "decisions": [],
            "missing_reasons": [],
            "wrong_acceptance_tests": [],
            "commit_message": commit_message,
        }
        return [
            result_message(structured_output=result, session_id=IMPLEMENTER_SESSION)
        ]

    return RoleTurn(IMPLEMENTER.name, turn)


def thinks_wrong(turn: RoleTurn, wrong: JsonValue) -> RoleTurn:
    """The implementer's turn, with `wrong` as an acceptance test it thinks is wrong."""

    def play(cwd: Path) -> list[RawMessage]:
        messages = turn.play(cwd)
        for message in messages:
            result = message.get("structured_output")
            if isinstance(result, dict):
                result["wrong_acceptance_tests"] = [wrong]
        return messages

    return replace(turn, play=play)


def finding(mark: str, problem: str) -> JsonValue:
    return {
        "file": "TILES.md",
        "line": 1,
        "label": "F1",
        "mark": mark,
        "problem": problem,
        "failure_case": "A game with no tiles.",
        "label_reason": "It breaks normal use.",
    }


def doc_finding(mark: str, problem: str) -> JsonValue:
    return {
        "file": "docs/functional-spec.md",
        "line": 3,
        "label": "F6",
        "label_reason": "A builder would build the wrong thing.",
        "mark": mark,
        "problem": problem,
        "failure_case": "A builder reads the item and deals no tiles.",
        "rewrite": "The game shall deal 7 tiles to each player.",
        "rewrite_reason": "It says how many tiles.",
    }


def doc_question(unclear: str) -> JsonValue:
    return {
        "file": "docs/functional-spec.md",
        "line": 5,
        "label": "V2",
        "mark": "to_check",
        "source_text": "Each player gets some tiles.",
        "unclear": unclear,
        "suggested_answer": "7 tiles.",
    }


def doc_mismatch(mark: str, comment_says: str) -> JsonValue:
    return {
        "file": "src/tiles.py",
        "line": 6,
        "label": "F11",
        "label_reason": "The docstring and the code disagree.",
        "mark": mark,
        "comment_says": comment_says,
        "code_does": "deal() hands each player 6 tiles.",
    }


def doc_to_check(problem: str) -> JsonValue:
    return {
        "file": "docs/functional-spec.md",
        "line": 4,
        "label": "V1",
        "mark": "to_check",
        "problem": problem,
        "what_to_check": "The comments on the issue.",
    }


@dataclass
class SeenReviewCopies:
    """A copy of each review copy a reviewer ran in, since the run removes them."""

    folder: Path
    copies: list[Path] = field(default_factory=list)

    def keep(self, cwd: Path, name: str) -> None:
        kept = self.folder / f"{name}-{len(self.copies) + 1}"
        shutil.copytree(cwd, kept, symlinks=True)
        self.copies.append(kept)


def quality_reviewer_result(findings: Sequence[JsonValue]) -> RawMessage:
    result: dict[str, JsonValue] = {
        "status": "done",
        "reason": f"{len(findings)} findings, and 0 dropped.",
        "findings": list(findings),
        "dropped": [],
    }
    return result_message(structured_output=result)


def quality_reviewer_turn(
    findings: Sequence[JsonValue],
    seen: SeenReviewCopies | None = None,
    timing: Timing = AT_ONCE,
) -> RoleTurn:
    def turn(cwd: Path) -> list[RawMessage]:
        if seen is not None:
            seen.keep(cwd, "quality-review")
        return [quality_reviewer_result(findings) | {"session_id": str(cwd)}]

    return RoleTurn(QUALITY_REVIEWER, turn, timing)


def stopped_quality_reviewer_turn(reason: str, timing: Timing = AT_ONCE) -> RoleTurn:
    """The reviewer stops, since it couldn't do a step."""
    stopped: JsonValue = {
        "status": "stopped",
        "reason": reason,
        "findings": [],
        "dropped": [],
    }
    return RoleTurn(
        QUALITY_REVIEWER,
        lambda _: [result_message(structured_output=stopped)],
        timing,
    )


@dataclass(frozen=True)
class DocReview:
    """What the doc reviewer hands back, list by list."""

    findings: Sequence[JsonValue] = ()
    mismatches: Sequence[JsonValue] = ()
    to_check: Sequence[JsonValue] = ()
    questions: Sequence[JsonValue] = ()
    status: str = "done"
    reason: str = "Nothing to report."


def doc_reviewer_turn(
    review: DocReview = DocReview(),
    seen: SeenReviewCopies | None = None,
    timing: Timing = AT_ONCE,
) -> RoleTurn:
    """The doc reviewer hands back `review`, which by default has no finding."""

    def turn(cwd: Path) -> list[RawMessage]:
        if seen is not None:
            seen.keep(cwd, "doc-review")
        result: dict[str, JsonValue] = {
            "status": review.status,
            "reason": review.reason,
            "findings": list(review.findings),
            "mismatches": list(review.mismatches),
            "to_check": list(review.to_check),
            "questions": list(review.questions),
            "dropped": [],
        }
        return [result_message(structured_output=result, session_id=str(cwd))]

    return RoleTurn(DOC_REVIEWER, turn, timing)


def open_fact_check_turn(finding_id: str, what_to_check: str) -> RoleTurn:
    """The fact checker leaves the finding with `finding_id` open."""

    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Left 1 finding open.",
            "settled": [],
            "still_open": [
                {
                    "finding_id": finding_id,
                    "tried": "The issue tool read #7, which has no comments.",
                    "why_open": "The count was settled in a session, not on GitHub.",
                    "what_to_check": what_to_check,
                }
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FACT_CHECKER, turn)


def accepting_fix_validator_turn(finding_ids: Sequence[str]) -> RoleTurn:
    """The fix validator accepts the implementer's answer to each finding in
    `finding_ids`."""

    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Accepted each answer.",
            "verdicts": [
                {
                    "finding_id": finding_id,
                    "accepted": True,
                    "reason": "The answer solves the finding's problem.",
                }
                for finding_id in finding_ids
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FIX_VALIDATOR, turn)


PASSING_MAKEFILE = "setup:\n\t@true\n\ncheck:\n\t@true\n\ntest:\n\t@true\n"


@pytest.fixture
def author(author: Path) -> Path:
    """The author's clone, of a project that meets the project contract."""
    push_files(
        author,
        {
            "Makefile": PASSING_MAKEFILE,
            "docs/functional-spec.md": "# Functional spec\n",
            "docs/technical-spec.md": "# Technical spec\n",
        },
    )
    return author


def push_files(author: Path, files: Mapping[str, str]) -> None:
    """Puts `files` on the project's default branch, in one commit."""
    for name, text in files.items():
        (author / name).parent.mkdir(parents=True, exist_ok=True)
        (author / name).write_text(text)
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", "Change the project", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)


ACCEPTANCE_BRANCH = "acceptance/issue-7"
# Each test file is a shell script that the project's `test` target runs.
MAKEFILE_WITH_TEST = "setup:\n\t@true\n\ncheck:\n\t@true\n\ntest:\n\t@sh '$(FILE)'\n"


def push_acceptance_branch(
    author: Path, files: Mapping[str, str], deleted: Sequence[str] = ()
) -> None:
    """Puts the issue's acceptance branch on GitHub, from the default branch."""
    run_git("switch", "--quiet", "--create", ACCEPTANCE_BRANCH, cwd=author)
    for name in deleted:
        run_git("rm", "--quiet", name, cwd=author)
    push_files_to(author, files, ACCEPTANCE_BRANCH)
    run_git("switch", "--quiet", "main", cwd=author)


def push_files_to(author: Path, files: Mapping[str, str], branch: str) -> None:
    for name, text in files.items():
        (author / name).parent.mkdir(parents=True, exist_ok=True)
        (author / name).write_text(text)
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", f"Change {branch}", cwd=author)
    run_git("push", "--quiet", "origin", branch, cwd=author)


def push_settings(author: Path, text: str) -> None:
    """Puts a settings file on the project's default branch."""
    commit_file(author, "software-factory.toml", text)
    run_git("push", "--quiet", "origin", "main", cwd=author)


def services(
    github: FakeGitHub,
    roles: ScriptedQuery,
    remote: Path,
    home: Path,
) -> Services:
    return Services(
        graphql=github,
        runner=RoleRunner(roles),
        home=home,
        remote=lambda repo: Remote(str(remote) if repo == REPO else ""),
        factory_version=FACTORY_VERSION,
        run_folder_name=RUN_FOLDER,
        role_users=FAKE_ROLE_USERS,
        factory_plugin=FACTORY_PLUGIN,
    )


def start_run(services: Services) -> PullRequest:
    request = RunRequest(repo=REPO, issue_number=ISSUE_NUMBER, started_at=STARTED)
    return asyncio.run(run(request, services))


def issue_comments(github: FakeGitHub) -> list[str]:
    return github.comments.get(github.issue(ISSUE_NUMBER).id, [])


def board_status(github: FakeGitHub) -> str | None:
    return github.board.status_of(github.issue(ISSUE_NUMBER))
