import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.definition import OPUS, RoleDefinition
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.fix_validator import (
    FIX_VALIDATOR,
    FixValidatorResult,
    aborts_job_for,
)
from software_factory.roles.role_result import RoleFailedError
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pydantic import JsonValue


def verdict(finding_id: str, *, accepted: bool = True) -> dict[str, JsonValue]:
    return {
        "finding_id": finding_id,
        "accepted": accepted,
        "reason": "The fix handles the empty list too.",
    }


def checked(
    *verdicts: dict[str, JsonValue], status: str = "done"
) -> dict[str, JsonValue]:
    return {
        "status": status,
        "reason": "Checked each answer.",
        "verdicts": list(verdicts),
    }


def start(given_ids: list[str], result: JsonValue) -> FixValidatorResult:
    """Runs a fix validator given the findings with `given_ids`, which hands back
    `result`."""
    definition = RoleDefinition(
        name=FIX_VALIDATOR,
        model=OPUS,
        effort="high",
        prompt="Check the answers.",
        tools=(),
        allowed_rules=(),
        turn_budget=100,
        result_model=FixValidatorResult,
        prompt_cache_ttl="5m",
        aborts_job=aborts_job_for(given_ids),
    )
    runner = RoleRunner(FakeQuery([[result_message(structured_output=result)]]))
    outcome = asyncio.run(
        runner.start(
            definition,
            "Check the answers to R1-1 and R1-2.",
            Path("/work/validate"),
            FAKE_ROLE_USERS.quality_reviewer,
        )
    )
    return outcome.result


def test_result_with_one_verdict_for_each_finding_given_is_kept() -> None:
    result = start(
        ["R1-1", "R1-2"],
        checked(verdict("R1-1"), verdict("R1-2", accepted=False)),
    )

    # TR-1.
    assert [(v.finding_id, v.accepted) for v in result.verdicts] == [
        ("R1-1", True),
        ("R1-2", False),
    ]


@pytest.mark.parametrize(
    ("verdicts", "named"),
    [
        # Leaves out a finding it was given.
        ([verdict("R1-1")], "R1-2"),
        # Gives a finding 2 verdicts.
        ([verdict("R1-1"), verdict("R1-2"), verdict("R1-1", accepted=False)], "R1-1"),
    ],
)
def test_result_that_doesnt_give_each_finding_one_verdict_aborts_the_job(
    verdicts: list[dict[str, JsonValue]], named: str
) -> None:
    # TR-439-5: the error names the finding the result doesn't fit.
    with pytest.raises(RoleFailedError, match=named):
        start(["R1-1", "R1-2"], checked(*verdicts))


def test_result_with_a_verdict_for_a_finding_not_given_aborts_the_job() -> None:
    verdicts = [verdict("R1-1"), verdict("R1-2"), verdict("R1-9")]

    # TR-439-6: the error names the finding it wasn't given.
    with pytest.raises(RoleFailedError, match="R1-9"):
        start(["R1-1", "R1-2"], checked(*verdicts))


def test_fix_validator_that_stopped_aborts_the_job() -> None:
    stopped = {**checked(), "status": "stopped", "reason": "git diff failed to run."}

    # TR-31.
    with pytest.raises(RoleFailedError, match="git diff failed to run"):
        start(["R1-1"], stopped)
