from typing import TYPE_CHECKING, Literal

from software_factory.roles.definition import ResultModel
from software_factory.roles.finding_ids import unfit_finding_ids

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

FIX_VALIDATOR = "fix validator"


class Verdict(ResultModel):
    finding_id: str
    # Whether it accepts the implementer's answer to the finding.
    accepted: bool
    # For an answer it doesn't accept, what's still wrong. For one it accepts, why.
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

    A result that leaves out a finding, gives one 2 verdicts, or gives one for a
    finding it wasn't given doesn't fit the role's task, so its job aborts (TR-30).
    """

    def aborts_job(result: FixValidatorResult) -> str | None:
        # Meets TR-31.
        if result.status == "stopped":
            return (
                f"The {FIX_VALIDATOR} stopped, since it couldn't do a step:"
                f" {result.reason}"
            )
        return unfit_finding_ids(
            FIX_VALIDATOR, [v.finding_id for v in result.verdicts], given_ids
        )

    return aborts_job
