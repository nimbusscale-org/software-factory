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
    from software_factory.roles.workflow_tool import WorkflowTool

PLAN_REVIEWER = "plan reviewer"

# Meets TR-56 and TR-36. No tool that edits, since the plan reviewer only reads and
# reports.
PLAN_REVIEWER_TOOLS = (
    # Read, Glob and Grep read the docs, the code and the acceptance test files the
    # plan is reviewed against.
    "Read",
    "Glob",
    "Grep",
    # Runs the git commands that read the history, which PLAN_REVIEWER_ALLOWED_RULES
    # lists.
    "Bash",
    # Look up what the repo doesn't hold, such as a library's docs, to suggest an
    # approach in the plan's place.
    "WebSearch",
    "WebFetch",
)

# The bare `Bash` rule would allow every command, so it isn't here.
PLAN_REVIEWER_ALLOWED_RULES = (
    # Read, Glob and Grep read the docs, the code and the acceptance test files the
    # plan is reviewed against.
    "Read",
    "Glob",
    "Grep",
    # Read the git history, such as a commit message that shows why the code the plan
    # changes is the way it is.
    "Bash(git log:*)",
    "Bash(git show:*)",
    "Bash(git blame:*)",
    # Look up what the repo doesn't hold, such as a library's docs, to suggest an
    # approach in the plan's place.
    "WebSearch",
    "WebFetch",
)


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
    # Meets TR-31: which step the plan reviewer couldn't do and what failed, or None
    # when it didn't stop.
    stopped_reason: str | None


def plan_review_aborts_job(result: PlanReviewerResult) -> str | None:
    """Why the plan reviewer's result aborts its job, or None when it doesn't: it
    stopped (TR-31), or it sends the plan to the owner with no reason.

    The plan comment says why a plan the plan reviewer didn't pass waits on the owner
    (FR-152), so without a reason it would have nothing to say.
    """
    if result.stopped_reason is not None:
        return (
            f"The {PLAN_REVIEWER} stopped, since it couldn't do a step:"
            f" {result.stopped_reason}"
        )
    if result.verdict == "to_owner" and not (result.to_owner_reason or "").strip():
        return (
            f"The {PLAN_REVIEWER} sent the plan to the owner, and gave no reason for"
            " it."
        )
    return None


def plan_reviewer_prompt() -> str:
    return without_top_comment(read_prompt("plan-reviewer.md"))


def plan_reviewer(
    issue_tool: WorkflowTool, pull_request_tool: WorkflowTool
) -> RoleDefinition[PlanReviewerResult]:
    return RoleDefinition(
        name=PLAN_REVIEWER,
        model=OPUS,
        effort="high",
        prompt=plan_reviewer_prompt(),
        tools=PLAN_REVIEWER_TOOLS,
        allowed_rules=PLAN_REVIEWER_ALLOWED_RULES,
        turn_cap=factory_config().settings.turn_caps.plan_reviewer,
        result_model=PlanReviewerResult,
        aborts_job=plan_review_aborts_job,
        # Read the project's issues and PRs (TD-66), such as the issue whose owner's
        # decisions settle a choice the plan makes, or a PR that tried an approach.
        workflow_tools=(issue_tool, pull_request_tool),
    )
