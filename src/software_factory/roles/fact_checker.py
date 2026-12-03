from collections import Counter
from typing import TYPE_CHECKING, Literal

from software_factory.roles.definition import ResultModel

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

FACT_CHECKER = "fact checker"


class SettledFinding(ResultModel):
    finding_id: str
    label: str
    # Why the label fits, and whether the change caused the problem.
    label_reason: str
    # Meets FR-111 and FR-71.
    mark: Literal["important", "pre_existing", "nit", "to_check", "dropped"]
    # What the fact checker ran or read, and what that showed, quoted.
    evidence: str


class OpenFinding(ResultModel):
    finding_id: str
    tried: str
    why_open: str
    what_to_check: str


class FactCheckerResult(ResultModel):
    status: Literal["done", "stopped"]
    reason: str
    settled: list[SettledFinding]
    still_open: list[OpenFinding]


def aborts_job_for(
    given_ids: Sequence[str],
) -> Callable[[FactCheckerResult], str | None]:
    """Why a fact checker's result aborts its job, for a fact checker given the
    findings with `given_ids`, or None when it doesn't.

    A result that leaves out a finding, gives one twice, or gives one it wasn't given
    doesn't fit the role's task, so its job aborts (TR-30).
    """

    def aborts_job(result: FactCheckerResult) -> str | None:
        # Meets TR-31.
        if result.status == "stopped":
            return (
                f"The {FACT_CHECKER} stopped, since it couldn't do a step:"
                f" {result.reason}"
            )
        return unfit_ids(result, given_ids)

    return aborts_job


def unfit_ids(result: FactCheckerResult, given_ids: Sequence[str]) -> str | None:
    """Why the result's finding IDs don't fit the findings the fact checker was
    given, or None when each one is in exactly one of its lists and no other ID is.
    """
    handed = Counter(
        [settled.finding_id for settled in result.settled]
        + [still_open.finding_id for still_open in result.still_open]
    )
    problems = []
    if left_out := [i for i in given_ids if i not in handed]:
        problems.append(f"It left out {', '.join(left_out)}.")
    if repeated := [i for i, count in handed.items() if count > 1]:
        problems.append(f"It gave {', '.join(repeated)} more than once.")
    if not_given := [i for i in handed if i not in given_ids]:
        problems.append(f"It gave {', '.join(not_given)}, which it wasn't given.")
    if not problems:
        return None
    return (
        f"The {FACT_CHECKER}'s result doesn't fit the findings it was given. "
        + " ".join(problems)
    )
