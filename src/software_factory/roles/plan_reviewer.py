from typing import TYPE_CHECKING, Literal

from software_factory.config import factory_config
from software_factory.roles.definition import (
    OPUS,
    ResultModel,
    RoleDefinition,
    read_prompt,
)

if TYPE_CHECKING:
    from software_factory.roles.workflow_tool import WorkflowTool

PLAN_REVIEWER = "plan reviewer"

# Meets TR-406-2 and TR-36. No tool that edits, since the plan reviewer only reads and
# reports.
PLAN_REVIEWER_TOOLS = (
    # Read, Glob and Grep read the blueprint, the specs and the code the PR's changes
    # are reviewed against.
    "Read",
    "Glob",
    "Grep",
    # Runs the git commands that read the history, which PLAN_REVIEWER_ALLOWED_RULES
    # lists.
    "Bash",
    # Look up what the repo doesn't hold, such as a library's docs, to suggest an
    # approach in the blueprint's place.
    "WebSearch",
    "WebFetch",
)

# The bare `Bash` rule would allow every command, so it isn't here.
PLAN_REVIEWER_ALLOWED_RULES = (
    "Read",
    "Glob",
    "Grep",
    # Read the git history, such as a doc as the head branch held it before the
    # planner's changes (FR-406-5), or a commit message that shows why the code the
    # blueprint changes is the way it is.
    "Bash(git log:*)",
    "Bash(git show:*)",
    "Bash(git blame:*)",
    "WebSearch",
    "WebFetch",
)


class PlanReviewerFinding(ResultModel):
    """Meets FR-406-10."""

    problem: str
    reasons: str
    # None when the plan reviewer suggests no approach in its place.
    suggested_approach: str | None
    # Meets FR-406-30.
    mark: Literal["important", "nit"]


class PlanReviewerResult(ResultModel):
    status: Literal["done", "stopped"]
    # Which step the plan reviewer couldn't do and what failed, when it stopped, or
    # empty.
    reason: str
    findings: list[PlanReviewerFinding]
    # Meets FR-406-14. None in the first review, which gives no verdict.
    verdict: Literal["passed", "to_owner"] | None
    # Why the PR's changes go to the owner, or None when the verdict isn't `to_owner`.
    to_owner_reason: str | None


def plan_review_aborts_job(result: PlanReviewerResult) -> str | None:
    """Why the plan reviewer's result aborts its job, or None when it doesn't: it
    stopped (TR-31), or it sends the PR's changes to the owner with no reason.

    A `to_owner` verdict needs a reason, since FR-406-21 calls for the plan reviewer's
    reasons when the PR's changes go to the owner.
    """
    if result.status == "stopped":
        reason = result.reason.strip() or "it gave no reason."
        return f"The {PLAN_REVIEWER} stopped, since it couldn't do a step: {reason}"
    if result.verdict == "to_owner" and not (result.to_owner_reason or "").strip():
        return (
            f"The {PLAN_REVIEWER} sent the PR's changes to the owner, and gave no"
            " reason for it."
        )
    return None


def plan_reviewer_prompt() -> str:
    """The plan reviewer's prompt, its own guide with no review rubric (TD-406-1)."""
    return read_prompt("plan-reviewer.md")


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
        turn_budget=factory_config().settings.turn_budgets.plan_reviewer,
        result_model=PlanReviewerResult,
        # Meets TD-410-1, since the plan reviewer resumes its session (TD-406-4).
        prompt_cache_ttl="1h",
        aborts_job=plan_review_aborts_job,
        # Read the project's issues and PRs (TD-406-2), such as the issue whose
        # owner's decisions settle a choice the blueprint makes, or a PR that tried an
        # approach.
        workflow_tools=(issue_tool, pull_request_tool),
    )
