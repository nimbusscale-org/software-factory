"""Tests of the function that runs the fix validator on the implementer's answers to a
round's important findings."""

import asyncio
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.config import factory_config
from software_factory.conftest import commit_file, run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.review_copy import ReviewDiff
from software_factory.github.review_findings import (
    FactCheck,
    NumberedFinding,
    ReviewerFinding,
)
from software_factory.loop.conftest import SeenReviewCopies
from software_factory.loop.contract import ContractError
from software_factory.loop.fix_validation import run_fix_validator
from software_factory.loop.reviewers import ReviewContext
from software_factory.roles.definition import OPUS
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import DeclinedFinding
from software_factory.roles.run import RoleFailedError, RoleRunner

if TYPE_CHECKING:
    from collections.abc import Callable

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage
    from software_factory.roles.fix_validator import FixValidatorResult

ISSUE_BODY = "## Why\n\nThe game needs tiles.\n"
SETUP_MARK = "built-by-setup"
EVIDENCE = "Ran `count_tiles([])`, which raised IndexError."
DECLINE_REASON = "The issue says the list is never empty, so no fix is needed."
EARLIER_REASON = "The fix still fails on a list of 1 tile."
PASSING_MAKEFILE = (
    f"setup:\n\ttouch {SETUP_MARK}\n\ncheck:\n\t@true\n\ntest:\n\t@true\n"
)


def important(finding_id: str, fact_check: FactCheck | None = None) -> NumberedFinding:
    return NumberedFinding(
        finding_id=finding_id,
        finding=ReviewerFinding(
            reviewer="quality reviewer",
            file="src/tiles.py",
            line=2,
            label="F1",
            mark="important",
            problem=f"`count_tiles` fails on an empty list ({finding_id}).",
            details=(("Why this label", "It breaks the command."),),
            in_result="/findings/0",
            fact_check=fact_check,
        ),
    )


def fix_validator_turn(
    accepted_ids: list[str], look: Callable[[Path], None] | None = None
) -> RoleTurn:
    """The fix validator accepts the answer to each finding in `accepted_ids`.

    `look` is called with the validation copy, while the fix validator runs in it.
    """

    def turn(cwd: Path) -> list[RawMessage]:
        if look is not None:
            look(cwd)
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each answer.",
            "verdicts": [
                {
                    "finding_id": finding_id,
                    "accepted": True,
                    "reason": "The fix handles the empty list.",
                }
                for finding_id in accepted_ids
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FIX_VALIDATOR, turn)


def project(tmp_path: Path, makefile: str) -> tuple[Path, ReviewDiff]:
    """A repo of the workflow's own, whose last commit is the implementer's answer,
    which fixes `count_tiles`."""
    repo = tmp_path / "repo"
    repo.mkdir()
    run_git("init", "--quiet", cwd=repo)
    (repo / "src").mkdir()
    commit_file(repo, "Makefile", makefile)
    reviewed = commit_file(
        repo, "src/tiles.py", "def count_tiles(tiles):\n    return tiles[0]\n"
    )
    answer = commit_file(
        repo, "src/tiles.py", "def count_tiles(tiles):\n    return len(tiles)\n"
    )
    return repo, ReviewDiff(start=reviewed, end=answer)


@dataclass(frozen=True)
class Answers:
    """The implementer's declines, and the fix validator's reasons from its first
    check, by finding ID."""

    declined: list[DeclinedFinding] = field(default_factory=list)
    earlier_reasons: dict[str, str] | None = None


def validate(
    roles: ScriptedQuery,
    work: tuple[Path, ReviewDiff],
    findings: list[NumberedFinding],
    answers: Answers | None = None,
) -> FixValidatorResult:
    """Runs the fix validator on the answers to `findings` in `work`, the repo and its
    answer's diff."""
    repo, diff = work
    answers = answers or Answers()
    review_context = ReviewContext(
        RoleRunner(roles),
        repo,
        diff,
        factory_config().settings.turn_caps,
        FAKE_ROLE_USERS,
        has_parent_issue=False,
    )
    return asyncio.run(
        run_fix_validator(
            review_context,
            ISSUE_BODY,
            findings,
            answers.declined,
            answers.earlier_reasons,
        )
    )


def test_fix_validator_gets_the_findings_the_answers_and_the_issue(
    tmp_path: Path,
) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    checked = FactCheck(
        reviewer_label="V1", label_reason="The code raises.", evidence=EVIDENCE
    )
    findings = [important("R1-1", checked), important("R1-2")]
    declined = [DeclinedFinding(finding_id="R1-2", reason=DECLINE_REASON)]
    roles = ScriptedQuery([fix_validator_turn(["R1-1", "R1-2"])])

    result = validate(roles, (repo, diff), findings, Answers(declined=declined))

    assert [v.finding_id for v in result.verdicts] == ["R1-1", "R1-2"]
    [prompt] = roles.prompts_of(FIX_VALIDATOR)
    # TR-439-1: each finding as the reviewer wrote it.
    assert "R1-1" in prompt
    assert "R1-2" in prompt
    assert "src/tiles.py:2" in prompt
    assert "`count_tiles` fails on an empty list (R1-1)." in prompt
    # TR-439-1: what the fact checker ran or read, and what that showed.
    assert EVIDENCE in prompt
    # TR-439-1: the implementer's answer to each.
    assert DECLINE_REASON in prompt
    # TR-439-1: the body of the run's issue.
    assert "The game needs tiles." in prompt


def test_second_check_gets_its_reasons_from_the_first(tmp_path: Path) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    roles = ScriptedQuery([fix_validator_turn(["R1-1"])])

    validate(
        roles,
        (repo, diff),
        [important("R1-1")],
        Answers(earlier_reasons={"R1-1": EARLIER_REASON}),
    )

    [prompt] = roles.prompts_of(FIX_VALIDATOR)
    # TR-439-1: its own reason for each from its first check.
    assert EARLIER_REASON in prompt


def test_validation_copy_holds_the_code_before_the_answer_with_the_answer_added(
    tmp_path: Path,
) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [fix_validator_turn(["R1-1"], lambda cwd: seen.keep(cwd, "validation"))]
    )

    validate(roles, (repo, diff), [important("R1-1")])

    [kept] = seen.copies
    [options] = roles.options_of(FIX_VALIDATOR)
    # TR-439-1: a copy of its own, with the code as it stands after the answer, and
    # the answer's changes.
    assert options.cwd is not None
    assert Path(options.cwd) != repo
    assert (kept / "src/tiles.py").read_text() == (
        "def count_tiles(tiles):\n    return len(tiles)\n"
    )
    changed = run_git("diff", "HEAD", "--name-only", cwd=kept)
    assert changed.split() == ["src/tiles.py"]
    before = run_git("show", "HEAD:src/tiles.py", cwd=kept)
    assert "return tiles[0]" in before


def test_validation_copy_holds_what_the_project_setup_builds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "as-role.log"
    monkeypatch.setenv("FAKE_AS_ROLE_LOG", str(log))
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    seen: dict[str, bool] = {}

    def look(cwd: Path) -> None:
        seen["built"] = (cwd / SETUP_MARK).exists()

    roles = ScriptedQuery([fix_validator_turn(["R1-1"], look)])

    validate(roles, (repo, diff), [important("R1-1")])

    # TR-439-2.
    assert seen["built"]
    ran = [line.split("\t") for line in log.read_text().splitlines()]
    setups = [user for user, command in ran if "setup" in shlex.split(command)]
    # TD-33: as the fix validator's user.
    assert setups == [FAKE_ROLE_USERS.fix_validator.name]
    assert FAKE_ROLE_USERS.fix_validator.name == "fix-validator"


def test_project_setup_that_fails_aborts_the_job(tmp_path: Path) -> None:
    failing = "setup:\n\t@echo 'python3: command not found'; exit 1\n"
    repo, diff = project(tmp_path, failing)
    roles = ScriptedQuery([fix_validator_turn(["R1-1"])])

    # TR-439-3.
    with pytest.raises(ContractError, match="python3: command not found"):
        validate(roles, (repo, diff), [important("R1-1")])

    assert not roles.calls


def test_each_check_starts_a_new_session(tmp_path: Path) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    roles = ScriptedQuery([fix_validator_turn(["R1-1"]), fix_validator_turn(["R1-1"])])

    validate(roles, (repo, diff), [important("R1-1")])
    validate(
        roles,
        (repo, diff),
        [important("R1-1")],
        Answers(earlier_reasons={"R1-1": EARLIER_REASON}),
    )

    # TR-439-4.
    assert [o.resume for o in roles.options_of(FIX_VALIDATOR)] == [None, None]


def test_result_that_leaves_out_a_finding_aborts_the_job(tmp_path: Path) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    roles = ScriptedQuery([fix_validator_turn(["R1-1"])])

    # TR-439-5.
    with pytest.raises(RoleFailedError, match="It left out R1-2"):
        validate(roles, (repo, diff), [important("R1-1"), important("R1-2")])


def test_fix_validator_has_only_the_tools_tr_439_1_gives_it(tmp_path: Path) -> None:
    repo, diff = project(tmp_path, PASSING_MAKEFILE)
    roles = ScriptedQuery([fix_validator_turn(["R1-1"])])

    validate(roles, (repo, diff), [important("R1-1")])

    [options] = roles.options_of(FIX_VALIDATOR)
    tools = set(options.tools or [])
    # TR-439-1: the docs and code in its validation copy, and its shell to run them.
    assert {"Read", "Glob", "Grep", "Bash"} <= tools
    # TR-439-1: no tool that edits, and no web.
    assert not {"Edit", "Write", "NotebookEdit", "WebSearch", "WebFetch"} & tools
    # AD-8.
    assert options.model == OPUS
    assert options.effort == "high"
