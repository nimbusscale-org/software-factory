import re
from typing import Literal

from software_factory.config import factory_config
from software_factory.roles.definition import (
    OPUS,
    ResultModel,
    RoleDefinition,
    read_prompt,
)

REVIEW_TARGET_PLACEHOLDER = "{{review_target}}"

QUALITY_REVIEWER = "quality reviewer"

# The review target the workflow names, since the review diff is the review copy's
# changes not yet committed (TD-29). Each reviewer's prompt names this target where it
# gives the git command for it, so the words have to match.
UNCOMMITTED_CHANGES = "the changes not yet committed"


class Finding(ResultModel):
    file: str
    line: int
    label: str
    # Meets FR-82.
    mark: Literal["important", "pre_existing", "nit", "to_check"]
    problem: str
    failure_case: str
    label_reason: str


class DroppedCandidate(ResultModel):
    file: str
    line: int
    problem: str
    label: str
    dropped_as: Literal["false_claim", "older_note", "earlier_finding"]
    reason: str


class QualityReviewerResult(ResultModel):
    status: Literal["done", "stopped"]
    reason: str
    findings: list[Finding]
    dropped: list[DroppedCandidate]


def stopped_reason(result: QualityReviewerResult) -> str | None:
    """Meets TR-31."""
    if result.status == "stopped":
        return (
            "The quality reviewer stopped, since it couldn't do a step:"
            f" {result.reason}"
        )
    return None


def reviewer_prompt(file_name: str, review_target: str) -> str:
    """A reviewer's prompt, with the review rubric at its end (TD-34)."""
    prompt = fill_review_target(read_prompt(file_name), review_target)
    return prompt + "\n" + review_rubric()


TOP_COMMENT = re.compile(r"\A<!--.*?-->\n+", re.DOTALL)


def review_rubric() -> str:
    """The review rubric, without its top comment."""
    return without_top_comment(read_prompt("review-rubric.md"))


def without_top_comment(prompt: str) -> str:
    """The prompt, without the comment at its top, if it has one.

    The comment is for whoever changes what it names, not for the model that gets the
    prompt.
    """
    return TOP_COMMENT.sub("", prompt, count=1)


def fill_review_target(template: str, review_target: str) -> str:
    """Names the review target in a reviewer's prompt."""
    if template.count(REVIEW_TARGET_PLACEHOLDER) != 1:
        message = f"A reviewer's prompt needs {REVIEW_TARGET_PLACEHOLDER} once."
        raise ValueError(message)
    return template.replace(REVIEW_TARGET_PLACEHOLDER, review_target)


# No tool that edits, since the reviewer only reads and reports (TR-36). Each one is
# also its own permission rule.
QUALITY_REVIEWER_TOOLS = (
    # Read, Glob and Grep read the code the review diff touches.
    "Read",
    "Glob",
    "Grep",
    # Reads the review diff, and runs the project's code to check a candidate.
    "Bash",
)


def quality_reviewer(review_target: str) -> RoleDefinition[QualityReviewerResult]:
    return RoleDefinition(
        name=QUALITY_REVIEWER,
        model=OPUS,
        effort="high",
        prompt=reviewer_prompt("quality-reviewer.md", review_target),
        tools=QUALITY_REVIEWER_TOOLS,
        allowed_rules=QUALITY_REVIEWER_TOOLS,
        turn_cap=factory_config().settings.turn_caps.quality_reviewer,
        result_model=QualityReviewerResult,
        # Meets TD-410-1, since each round starts it in a new session (TR-6).
        prompt_cache_ttl="5m",
        aborts_job=stopped_reason,
    )
