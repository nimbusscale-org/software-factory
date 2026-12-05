from collections import Counter
from typing import TYPE_CHECKING, Literal

from software_factory.config import factory_config
from software_factory.roles.definition import (
    OPUS,
    ResultModel,
    RoleDefinition,
    read_prompt,
)
from software_factory.roles.quality_reviewer import without_top_comment

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

FIX_VALIDATOR = "fix validator"

# No tool that edits, and no web, since the fix validator judges an answer from the
# docs and code in its validation copy (TR-439-1). Each one is also its own permission
# rule.
FIX_VALIDATOR_TOOLS = (
    # Read, Glob and Grep read the code an answer changed, and the code around it.
    "Read",
    "Glob",
    "Grep",
    # Reads the answer's changes, and runs the project's code to try a case a finding
    # covers.
    "Bash",
)


def fix_validator_prompt() -> str:
    return without_top_comment(read_prompt("fix-validator.md"))


def fix_validator(given_ids: Sequence[str]) -> RoleDefinition[FixValidatorResult]:
    """The fix validator, given the findings with `given_ids`."""
    return RoleDefinition(
        name=FIX_VALIDATOR,
        model=OPUS,
        effort="high",
        prompt=fix_validator_prompt(),
        tools=FIX_VALIDATOR_TOOLS,
        allowed_rules=FIX_VALIDATOR_TOOLS,
        turn_cap=factory_config().settings.turn_caps.fix_validator,
        result_model=FixValidatorResult,
        # Meets TD-410-1, since each check starts it in a new session (TR-439-4).
        prompt_cache_ttl="5m",
        aborts_job=aborts_job_for(given_ids),
    )


class Verdict(ResultModel):
    finding_id: str
    # Whether the fix solves its finding, or the decline's reason holds.
    accepted: bool
    # For an answer it didn't accept, what's still wrong. For one it accepted, why.
    reason: str


class FixValidatorResult(ResultModel):
    status: Literal["done", "stopped"]
    reason: str
    verdicts: list[Verdict]


def aborts_job_for(
    given_ids: Sequence[str],
) -> Callable[[FixValidatorResult], str | None]:
    """Why a fix validator's result aborts its job, for a fix validator given the
    findings with `given_ids`, or None when it doesn't.

    Meets TR-439-5. A verdict for a finding it wasn't given aborts the job too.
    """

    def aborts_job(result: FixValidatorResult) -> str | None:
        # Meets TR-31.
        if result.status == "stopped":
            return (
                f"The {FIX_VALIDATOR} stopped, since it couldn't do a step:"
                f" {result.reason}"
            )
        return unfit_ids(result, given_ids)

    return aborts_job


def unfit_ids(result: FixValidatorResult, given_ids: Sequence[str]) -> str | None:
    """Why the result's verdicts don't fit the findings the fix validator was given,
    or None when each one has exactly one verdict and no other ID has one."""
    handed = Counter(v.finding_id for v in result.verdicts)
    problems = []
    if left_out := [i for i in given_ids if i not in handed]:
        problems.append(f"It left out {', '.join(left_out)}.")
    if repeated := [i for i, count in handed.items() if count > 1]:
        problems.append(f"It gave {', '.join(repeated)} more than one verdict.")
    if not_given := [i for i in handed if i not in given_ids]:
        problems.append(f"It gave {', '.join(not_given)}, which it wasn't given.")
    if not problems:
        return None
    return (
        f"The {FIX_VALIDATOR}'s result doesn't fit the findings it was given. "
        + " ".join(problems)
    )
