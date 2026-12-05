"""Tests of the function that runs the fact checker on a round's findings to check."""

import asyncio
import shlex
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.config import factory_config
from software_factory.conftest import commit_file, run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.command import CommitId
from software_factory.git.review_copy import ReviewDiff
from software_factory.github.review_findings import NumberedFinding, ReviewerFinding
from software_factory.loop.conftest import SeenReviewCopies
from software_factory.loop.contract import ContractError
from software_factory.loop.fact_check import run_fact_checker
from software_factory.loop.messages import ReviewedWork, TaskIssue
from software_factory.loop.reviewers import ReviewContext
from software_factory.roles.definition import OPUS
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.run import RoleFailedError, RoleRunner

if TYPE_CHECKING:
    from collections.abc import Callable

    from pydantic import JsonValue

    from software_factory.roles.fact_checker import FactCheckerResult
    from software_factory.roles.fake_agent_sdk import RawMessage

ISSUE_BODY = "## Why\n\nThe game needs tiles.\n"
ACCEPTANCE_FILE = "tests/test_tiles.py"
WHAT_TO_CHECK = "Read issue #12, and see whether it's closed."
SETUP_MARK = "built-by-setup"
RUBRIC_FILE = Path(__file__).parent.parent / "prompts" / "review-rubric.md"
RUBRIC = RUBRIC_FILE.read_text(encoding="utf-8")


def to_check(finding_id: str) -> NumberedFinding:
    return NumberedFinding(
        finding_id=finding_id,
        finding=ReviewerFinding(
            reviewer="doc reviewer",
            file="docs/blueprints/tiles.md",
            line=4,
            label="V1",
            mark="to_check",
            problem=(
                f"The blueprint is retired, but issue #12 may be open ({finding_id})."
                f"\n\nWhat to check: {WHAT_TO_CHECK}"
            ),
            details=(),
            in_result="/to_check/0",
        ),
    )


def settled(finding_id: str) -> JsonValue:
    return {
        "finding_id": finding_id,
        "label": "F3",
        "label_reason": "The change retires the blueprint while #12 is open.",
        "mark": "important",
        "evidence": "The issue tool read #12, whose state is OPEN.",
    }


def fact_checker_turn(
    settled_ids: list[str], look: Callable[[Path], None] | None = None
) -> RoleTurn:
    """The fact checker settles each finding in `settled_ids` as important.

    `look` is called with the check copy, while the fact checker runs in it.
    """

    def turn(cwd: Path) -> list[RawMessage]:
        if look is not None:
            look(cwd)
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each finding.",
            "settled": [settled(i) for i in settled_ids],
            "still_open": [],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FACT_CHECKER, turn)


def project(tmp_path: Path, makefile: str) -> tuple[Path, ReviewDiff]:
    """A repo of the workflow's own, with a review diff that changes the blueprint."""
    repo = tmp_path / "repo"
    repo.mkdir()
    run_git("init", "--quiet", cwd=repo)
    (repo / "docs" / "blueprints").mkdir(parents=True)
    commit_file(repo, "Makefile", makefile)
    start = commit_file(repo, "docs/blueprints/tiles.md", "status: active\n")
    end = commit_file(repo, "docs/blueprints/tiles.md", "status: retired\n")
    return repo, ReviewDiff(start=start, end=end)


PASSING_MAKEFILE = (
    f"setup:\n\ttouch {SETUP_MARK}\n\ncheck:\n\t@true\n\ntest:\n\t@true\n"
)


def check(
    roles: ScriptedQuery,
    repo: Path,
    diff: ReviewDiff,
    finding_ids: list[str],
) -> FactCheckerResult:
    review_context = ReviewContext(
        RoleRunner(roles),
        repo,
        diff,
        factory_config().settings.turn_caps,
        FAKE_ROLE_USERS,
        has_parent_issue=False,
    )
    return asyncio.run(
        run_fact_checker(
            review_context,
            ReviewedWork(TaskIssue(ISSUE_BODY), (ACCEPTANCE_FILE,)),
            [to_check(i) for i in finding_ids],
            fake_issue_tool([]),
        )
    )


def test_fact_checker_gets_its_findings_the_issue_and_the_acceptance_files(
    tmp_path: Path,
) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    roles = ScriptedQuery([fact_checker_turn(["R1-1"])])

    result = check(roles, repo, diff, ["R1-1"])

    assert [s.finding_id for s in result.settled] == ["R1-1"]
    [prompt] = roles.prompts_of(FACT_CHECKER)
    # TR-50.
    assert "R1-1" in prompt
    assert "docs/blueprints/tiles.md:4" in prompt
    assert "issue #12 may be open" in prompt
    assert WHAT_TO_CHECK in prompt
    assert "The game needs tiles." in prompt
    assert ACCEPTANCE_FILE in prompt


def test_check_copy_holds_the_code_before_the_diff_with_the_diff_added(
    tmp_path: Path,
) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [fact_checker_turn(["R1-1"], lambda cwd: seen.keep(cwd, "check"))]
    )

    check(roles, repo, diff, ["R1-1"])

    [kept] = seen.copies
    [options] = roles.options_of(FACT_CHECKER)
    # TR-50, TD-63: a copy of its own, with one commit, which holds the code before
    # the review diff, and the review diff added.
    assert options.cwd is not None
    assert Path(options.cwd) != repo
    assert len(run_git("log", "--format=%H", cwd=kept).split()) == 1
    blueprint_at_head = run_git("show", "HEAD:docs/blueprints/tiles.md", cwd=kept)
    assert blueprint_at_head.strip() == "status: active"
    changed = run_git("diff", "HEAD", "--name-only", cwd=kept)
    assert changed.split() == ["docs/blueprints/tiles.md"]
    assert (kept / "docs/blueprints/tiles.md").read_text() == "status: retired\n"


def test_later_rounds_check_copy_shows_the_runs_earlier_work(tmp_path: Path) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    earlier_work_start = run_git("rev-parse", f"{diff.start}~1", cwd=repo)
    later = ReviewDiff(diff.start, diff.end, CommitId(earlier_work_start))
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [fact_checker_turn(["R2-1"], lambda cwd: seen.keep(cwd, "check"))]
    )

    check(roles, repo, later, ["R2-1"])

    [kept] = seen.copies
    # TD-63: the run's earlier work between its two commits, and the review diff not
    # yet committed.
    assert len(run_git("log", "--format=%H", cwd=kept).split()) == 2
    earlier = run_git("diff", "HEAD~1", "HEAD", "--name-status", cwd=kept)
    assert earlier == "A\tdocs/blueprints/tiles.md"
    changed = run_git("diff", "HEAD", "--name-only", cwd=kept)
    assert changed.split() == ["docs/blueprints/tiles.md"]


def test_check_copy_holds_what_the_project_setup_builds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "as-role.log"
    monkeypatch.setenv("FAKE_AS_ROLE_LOG", str(log))
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    seen: dict[str, bool] = {}

    def look(cwd: Path) -> None:
        seen["built"] = (cwd / SETUP_MARK).exists()

    roles = ScriptedQuery([fact_checker_turn(["R1-1"], look)])

    check(roles, repo, diff, ["R1-1"])

    # TR-51.
    assert seen["built"]
    ran = [line.split("\t") for line in log.read_text().splitlines()]
    setups = [user for user, command in ran if "setup" in shlex.split(command)]
    # TD-33: as the fact checker's user.
    assert setups == [FAKE_ROLE_USERS.fact_checker.name]
    assert FAKE_ROLE_USERS.fact_checker.name == "fact-checker"


def test_project_setup_that_fails_aborts_the_job(tmp_path: Path) -> None:
    failing = "setup:\n\t@echo 'python3: command not found'; exit 1\n"
    repo, diff = project(tmp_path, failing)
    roles = ScriptedQuery([fact_checker_turn(["R1-1"])])

    # TR-52.
    with pytest.raises(ContractError, match="python3: command not found"):
        check(roles, repo, diff, ["R1-1"])

    assert not roles.calls


def test_result_that_leaves_out_a_finding_aborts_the_job(tmp_path: Path) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    roles = ScriptedQuery([fact_checker_turn(["R1-1"])])

    # TR-30: its result is checked against the findings it was given.
    with pytest.raises(RoleFailedError, match="It left out R1-2"):
        check(roles, repo, diff, ["R1-1", "R1-2"])


def test_fact_checker_has_only_the_tools_and_access_tr_50_gives_it(
    tmp_path: Path,
) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    roles = ScriptedQuery([fact_checker_turn(["R1-1"])])

    check(roles, repo, diff, ["R1-1"])

    [options] = roles.options_of(FACT_CHECKER)
    tools = set(options.tools or [])
    # TR-50: the web, its check copy's shell, and the project's issues.
    assert {"Read", "Glob", "Grep", "Bash", "WebSearch", "WebFetch"} <= tools
    assert "mcp__workflow__read_issue" in options.allowed_tools
    # TR-50: no tool that edits.
    assert not {"Edit", "Write", "NotebookEdit"} & tools
    # TR-50: not the project's PRs and commits on GitHub.
    assert "WebFetch(domain:github.com)" in options.disallowed_tools
    assert "Bash(gh:*)" in options.disallowed_tools
    # TR-50: no call to Claude.
    assert "Bash(claude:*)" in options.disallowed_tools
    # AD-8.
    assert options.model == OPUS
    assert options.effort == "high"
    # TD-34.
    system_prompt = options.system_prompt
    assert isinstance(system_prompt, dict)
    assert str(system_prompt.get("append")).endswith(
        RUBRIC[RUBRIC.index("# Review rubric\n") :]
    )
