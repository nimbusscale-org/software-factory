from typing import Literal

from software_factory.roles.definition import ResultModel


class PlanDecision(ResultModel):
    # The text of the issue or the docs that the point is in.
    about: str
    unclear: str
    decision: str


class Plan(ResultModel):
    """Meets FR-134. The plan's edits to the specs are in the planner's copy."""

    approach: str
    decisions: list[PlanDecision]
    # Each acceptance test file the planner added, as a path from the repo's root.
    test_files: list[str]


class PlanAnswer(ResultModel):
    """The planner's answer to one concern or finding from a review of its plan
    (FR-144)."""

    # The ID the concern or finding was given to the planner with.
    point_id: str
    taken: bool
    # Can be empty for a point the planner took, and for a minor point or a nit it
    # declined (FR-144).
    reason: str


class PlannerResult(ResultModel):
    # CS-8 keeps both fields, so `status` says which one holds the result. The other
    # one is empty.
    status: Literal["questions", "plan"]
    # Meets FR-132 and FR-133.
    questions: list[str]
    plan: Plan | None
    # Empty in the planner's first result, which answers no review.
    answers: list[PlanAnswer]
