"""Tests of the fix validator's check of the implementer's answer to a fix request."""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import implementer_turn, issue_comments
from software_factory.loop.test_continued_run import (
    FIRST_FIX,
    FIRST_ID,
    HOW_FIXED,
    answer_turn,
    ask_for_a_fix,
    finished_run,
    handed_back,
    resume,
    run_services,
)
from software_factory.loop.test_run_comment_check import (
    TILES,
    TILES_FILE,
    FakeCommentCheck,
)
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.loop.shared_setups import SharedSetups

REVIEW_LIST = "reviews.jsonl"
DECLINED = "The rules say a deal is 6 tiles when there are 5 players."
STILL_SIX = "The deal still hands out 6 tiles when there are 5 players."
STILL_SIX_AGAIN = "The second fix hands out 6 tiles when there are 3 players."


def verdicts_on(finding_ids: Sequence[str]) -> RoleTurn:
    """The fix validator hands back a verdict for each ID in `finding_ids`, in turn, so
    one that's there twice has two."""
    verdicts: list[JsonValue] = [
        {"finding_id": finding_id, "accepted": True, "reason": "The answer holds."}
        for finding_id in finding_ids
    ]
    result: dict[str, JsonValue] = {
        "status": "done",
        "reason": "Checked the answer.",
        "verdicts": verdicts,
    }
    return RoleTurn(FIX_VALIDATOR, lambda _: [result_message(structured_output=result)])


def test_only_the_fix_validator_checks_the_answer_to_a_fix_request(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    # A file with code comments, which the comment check reads in the issue's work.
    roles = ScriptedQuery(
        [answer_turn({TILES_FILE: TILES}), fix_validator_turn({FIRST_ID: None})]
    )
    comment_check = FakeCommentCheck()
    services = replace(
        run_services(github, roles, remote, tmp_path),
        comment_check_query=comment_check,
    )

    resume(services)

    # FR-744-16.
    assert [call.role for call in roles.calls] == [IMPLEMENTER.name, FIX_VALIDATOR]
    assert comment_check.texts == []
    [prompt] = roles.prompts_of(FIX_VALIDATOR)
    # TR-744-4: the fix request, in place of findings.
    assert FIRST_ID in prompt
    assert FIRST_FIX in prompt
    # TR-439-1: the body of the run's issue, and the implementer's answer, with no
    # account of how it fixed the problem.
    assert "The game needs tiles." in prompt
    assert "Fixed." in prompt
    assert HOW_FIXED not in prompt
    # TR-467-1.
    assert "The answer changed no file." not in prompt
    # FR-744-3, FR-440-1: the verdict is on the fix request.
    [check] = handed_back(tmp_path, "fix_validator", FIRST_ID)
    result = check["result"]
    assert isinstance(result, dict)
    verdicts = result["verdicts"]
    assert isinstance(verdicts, list)
    [verdict] = verdicts
    assert isinstance(verdict, dict)
    assert (verdict["finding_id"], verdict["accepted"]) == (FIRST_ID, True)


def test_fix_validator_gets_the_reason_of_a_declined_fix_request(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = ScriptedQuery(
        [
            implementer_turn({}, "Decline", declined=[(FIRST_ID, DECLINED)]),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    [prompt] = roles.prompts_of(FIX_VALIDATOR)
    # TR-439-1: the implementer's answer.
    assert "Declined, with this reason:" in prompt
    assert DECLINED in prompt
    # TR-467-1.
    assert "The answer changed no file." in prompt


def test_answer_that_isnt_accepted_goes_back_once_and_is_checked_again(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = ScriptedQuery(
        [
            answer_turn({"TILES.md": "6 or 7 tiles\n"}),
            fix_validator_turn({FIRST_ID: STILL_SIX}),
            answer_turn(
                {"TILES.md": "7 tiles\n"},
                lambda cwd: (cwd / ".git" / "broken").touch(),
            ),
            answer_turn({}, lambda cwd: (cwd / ".git" / "broken").unlink()),
            fix_validator_turn({FIRST_ID: STILL_SIX_AGAIN}),
        ]
    )
    services = run_services(github, roles, remote, tmp_path)

    resume(replace(services, review_list=tmp_path / REVIEW_LIST))

    # FR-744-3, FR-440-4, FR-794-1, FR-440-5: the second answer passes the check step
    # before its check, and no third answer follows.
    assert [call.role for call in roles.calls] == [
        IMPLEMENTER.name,
        FIX_VALIDATOR,
        IMPLEMENTER.name,
        IMPLEMENTER.name,
        FIX_VALIDATOR,
    ]
    given_back = roles.prompts_of(IMPLEMENTER.name)[1]
    # FR-744-3, FR-440-4.
    assert FIRST_ID in given_back
    assert STILL_SIX in given_back
    first, second = roles.prompts_of(FIX_VALIDATOR)
    # TR-439-1: its own reason from its first check, only in the second.
    assert "Your reason from your first check" not in first
    assert "Your reason from your first check" in second
    assert STILL_SIX in second
    assert FIRST_FIX in second
    # TR-439-4.
    assert [o.resume for o in roles.options_of(FIX_VALIDATOR)] == [None, None]
    # FR-744-3, FR-440-6: the owner gets what's still wrong.
    assert STILL_SIX_AGAIN in issue_comments(github)[-1]
    lines = (tmp_path / REVIEW_LIST).read_text().splitlines()
    checks = [json.loads(line) for line in lines]
    # FR-448-2: a line for each check, which names the fix request and no round.
    assert [
        (c["checker"], c["fix_request"], c["round_number"], c["reviewers"])
        for c in checks
    ] == [(FIX_VALIDATOR, FIRST_ID, None, {})] * 2
    assert [
        [(v["finding_id"], v["accepted"], v["reason"]) for v in c["result"]["verdicts"]]
        for c in checks
    ] == [[(FIRST_ID, False, STILL_SIX)], [(FIRST_ID, False, STILL_SIX_AGAIN)]]


@pytest.mark.parametrize(
    "finding_ids",
    [[], [FIRST_ID, FIRST_ID], [FIRST_ID, "R1-1"]],
    ids=["left out", "given twice", "not given"],
)
def test_verdicts_that_dont_fit_the_fix_request_abort_the_job(
    shared_setups: SharedSetups, tmp_path: Path, finding_ids: list[str]
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = ScriptedQuery(
        [answer_turn({"TILES.md": "7 tiles\n"}), verdicts_on(finding_ids)]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # TR-439-5, TR-439-6.
    assert [call.role for call in roles.calls] == [IMPLEMENTER.name, FIX_VALIDATOR]
    assert handed_back(tmp_path, "fix_validator", FIRST_ID) == []
    # The reason names the ID the verdicts are wrong about.
    wrong_about = finding_ids[-1] if finding_ids else FIRST_ID
    assert wrong_about in issue_comments(github)[-1]
