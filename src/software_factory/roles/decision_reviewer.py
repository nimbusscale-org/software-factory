from typing import TYPE_CHECKING, Literal

from software_factory.config import factory_config
from software_factory.roles.definition import OPUS, ResultModel, RoleDefinition
from software_factory.roles.quality_reviewer import DroppedCandidate, reviewer_prompt

if TYPE_CHECKING:
    from software_factory.roles.workflow_tool import WorkflowTool

DECISION_REVIEWER = "decision reviewer"

# No tool that edits, since the reviewer only reads and reports (TR-36).
DECISION_REVIEWER_TOOLS = ("Read", "Grep", "Glob", "Bash")

# Meets TR-36. The bare `Bash` rule would allow every command, so it isn't here.
DECISION_REVIEWER_ALLOWED_RULES = (
    # Read, Grep and Glob read the docs and the code a decision is carried out in.
    "Read",
    "Grep",
    "Glob",
    # Reads the review diff.
    "Bash(git diff:*)",
)


class DecisionFinding(ResultModel):
    file: str
    line: int
    label: str
    label_reason: str
    # Meets FR-596-1 and FR-598-1. It has no nit, since none of its labels is a note
    # label.
    mark: Literal["important", "pre_existing", "to_check"]
    problem: str
    failure_case: str


class DecisionReviewerResult(ResultModel):
    status: Literal["done", "stopped"]
    reason: str
    findings: list[DecisionFinding]
    dropped: list[DroppedCandidate]


def stopped_reason(result: DecisionReviewerResult) -> str | None:
    """Meets TR-31."""
    if result.status == "stopped":
        return (
            "The decision reviewer stopped, since it couldn't do a step:"
            f" {result.reason}"
        )
    return None


def decision_reviewer_prompt(review_target: str) -> str:
    return reviewer_prompt("decision-reviewer.md", review_target)


def decision_reviewer(
    review_target: str, issue_tool: WorkflowTool
) -> RoleDefinition[DecisionReviewerResult]:
    return RoleDefinition(
        name=DECISION_REVIEWER,
        model=OPUS,
        effort="high",
        prompt=decision_reviewer_prompt(review_target),
        tools=DECISION_REVIEWER_TOOLS,
        allowed_rules=DECISION_REVIEWER_ALLOWED_RULES,
        turn_budget=factory_config().settings.turn_budgets.decision_reviewer,
        result_model=DecisionReviewerResult,
        # Meets TD-410-1.
        prompt_cache_ttl="5m",
        aborts_job=stopped_reason,
        # Meets TD-590-1.
        workflow_tools=(issue_tool,),
    )
