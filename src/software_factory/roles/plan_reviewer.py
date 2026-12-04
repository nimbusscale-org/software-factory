from typing import Literal

from software_factory.roles.definition import ResultModel


class Concern(ResultModel):
    """Meets FR-142."""

    concern: str
    reasons: str
    # None when the plan reviewer suggests no approach in the plan's place.
    suggested_approach: str | None
    minor: bool


class PlanReviewerResult(ResultModel):
    concerns: list[Concern]
    # Meets FR-146. None in the plan reviewer's first review, which gives no verdict.
    verdict: Literal["passed", "to_owner"] | None
    # Why the plan goes to the owner, or None when the verdict isn't `to_owner`.
    to_owner_reason: str | None
