"""Tests of a role run of the fix validator, and of its eval case."""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from software_factory.conftest import run_git
from software_factory.evals.case import load_case
from software_factory.evals.eval_run import EvalServices, role_model, run_role_run
from software_factory.evals.reviewer_findings import quality_reviewer_finding
from software_factory.evals.test_case import write_case
from software_factory.evals.test_eval_run import FakeJudges
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.github.review_findings import NumberedFinding
from software_factory.loop.answer_messages import FindingAnswers, fix_validator_message
from software_factory.loop.conftest import SeenReviewCopies
from software_factory.loop.messages import (
    TaskIssue,
)
from software_factory.loop.test_run_fix_validator import fix_validator_turn
from software_factory.roles.definition import OPUS
from software_factory.roles.fake_agent_sdk import FakeQuery, ScriptedQuery
from software_factory.roles.fix_validator import FIX_VALIDATOR

if TYPE_CHECKING:
    from pydantic import JsonValue

REPO_ROOT = Path(__file__).parents[3]
ISSUE_BODY = "## Why\n\nThe cart needs a total of every price.\n"
DECLINE_REASON = "The issue asks for a total, not for prices in another currency."
ACCEPTS = "The fix validator accepts the fix of R1-1."
# `main` holds the work the findings are about, and the checked-out branch holds the
# implementer's answer.
PLACE_FILES = """\
set -eu
git init -q -b main
printf 'setup:\\n\\t@true\\n' > Makefile
echo 'def total(prices): return sum(prices[:-1])' > prices.py
git add -A
git commit -q -m 'Add the total'
git checkout -q -b answer
echo 'def total(prices): return sum(prices)' > prices.py
git add -A
git commit -q -m 'Answer the findings'
"""


def important(problem: str) -> dict[str, JsonValue]:
    """The fields of an important finding in the quality reviewer's result schema."""
    return {
        "file": "prices.py",
        "line": 1,
        "label": "F1",
        "mark": "important",
        "problem": problem,
        "failure_case": "A cart of 2, 3 and 5 totals 5.",
        "label_reason": "It breaks normal use.",
    }


SKIPS = important("The total skips the last price.")
CURRENCY = important("The total ignores each price's currency.")


def test_role_run_of_the_fix_validator_gets_its_cases_findings_answers_and_changes(
    tmp_path: Path,
) -> None:
    role: JsonValue = {
        "name": "fix-validator",
        "runs": 1,
        # Out of ID order, since the fix validator gets them in ID order.
        "findings_to_validate": [
            {"id": "R1-2", "reviewer": "quality-reviewer", **CURRENCY}
            | {"declined": DECLINE_REASON},
            {"id": "R1-1", "reviewer": "quality-reviewer", **SKIPS},
        ],
    }
    folder = write_case(
        tmp_path / "cases" / "answers",
        {
            "case.yaml": yaml.safe_dump(
                {
                    "name": "answers",
                    "description": "D.",
                    "tier": "extended",
                    "tags": [],
                    "default": "role",
                    "role": role,
                }
            ),
            "place-files.sh": PLACE_FILES,
            "issue.md": ISSUE_BODY,
            "graders/role/01-accepts.md": f"---\ntype: llm\n---\n\n{ACCEPTS}\n",
        },
    )
    case = load_case(folder)
    assert case.role is not None
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [fix_validator_turn(["R1-1", "R1-2"], lambda cwd: seen.keep(cwd, "validation"))]
    )
    services = EvalServices(
        role_query=roles,
        judge_query=FakeJudges({"accepts": ["pass"] * 3}),
        session_query=FakeQuery([]),
        transcripts=tmp_path / "transcripts",
        role_users=FAKE_ROLE_USERS,
    )

    record = asyncio.run(run_role_run(case, case.role, 1, services))

    assert record.role_error is None
    [call] = roles.calls
    # TR-38.
    assert call.role == FIX_VALIDATOR
    # TR-47: the findings and the implementer's answers its eval case sets, in ID
    # order, in the message a run starts the fix validator with.
    expected = [
        NumberedFinding("R1-1", quality_reviewer_finding(SKIPS)),
        NumberedFinding("R1-2", quality_reviewer_finding(CURRENCY)),
    ]
    assert call.prompt == fix_validator_message(
        TaskIssue(ISSUE_BODY),
        expected,
        FindingAnswers(declined={"R1-2": DECLINE_REASON}),
        changed_no_file=False,
    )
    # TR-53, TD-62.
    assert {"WebSearch", "WebFetch"} <= set(call.options.disallowed_tools)
    # TR-47: the answer's changes, on the work the findings are about, as a run's
    # validation copy holds them.
    [kept] = seen.copies
    assert (kept / "prices.py").read_text() == "def total(prices): return sum(prices)\n"
    assert run_git("diff", "HEAD", "--name-only", cwd=kept).split() == ["prices.py"]
    assert "prices[:-1]" in run_git("show", "HEAD:prices.py", cwd=kept)


def test_fix_validators_eval_case_loads() -> None:
    case = load_case(REPO_ROOT / "evals" / "cases" / "fix-validator-verdicts")

    assert case.role is not None
    # TD-50, TR-47: four important findings, two of them declined, each with a
    # grader.
    assert case.role.role_name == "fix-validator"
    assert len(case.role.findings_to_validate) == 4
    assert {n.finding.mark for n in case.role.findings_to_validate} == {"important"}
    assert len(case.role.answers.declined) == 2
    assert len(case.role.graders) == 4
    # TR-38: the eval run's summary records the fix validator's own model.
    assert role_model(case.role) == OPUS
