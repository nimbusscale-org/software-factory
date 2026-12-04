from typing import Literal

from software_factory.config import factory_config
from software_factory.roles.definition import (
    FACTORY_PLUGIN,
    OPUS,
    ResultModel,
    RoleDefinition,
    read_prompt,
)
from software_factory.roles.quality_reviewer import (
    DroppedCandidate,
    reviewer_prompt,
    without_top_comment,
)

DOC_REVIEWER = "doc reviewer"

SUB_ISSUE_PLACEHOLDER = "{{sub_issue}}"

# The prompt gives this path in the command it runs, so the two have to match.
CHECK_DOCS_SCRIPT = FACTORY_PLUGIN / "skills" / "standards" / "check_docs.py"

# No tool that edits, since the reviewer only reads and reports (TR-36).
DOC_REVIEWER_TOOLS = ("Read", "Grep", "Glob", "Bash")

# Meets TR-36. The bare `Bash` rule would allow every command, so it isn't here.
DOC_REVIEWER_ALLOWED_RULES = (
    # Read, Grep and Glob read the docs, and the code a comment is on.
    "Read",
    "Grep",
    "Glob",
    # Reads the review diff.
    "Bash(git diff:*)",
    # Runs the doc check script on the review diff.
    f"Bash(python3 {CHECK_DOCS_SCRIPT}:*)",
)


class DocFinding(ResultModel):
    """A finding with an F or N label, other than F11."""

    file: str
    line: int
    label: str
    label_reason: str
    # Meets FR-82 and FR-71. A finding to check goes in `to_check` or `questions`
    # instead, except one about an acceptance test, which keeps its F or N label.
    mark: Literal["important", "pre_existing", "nit", "to_check"]
    problem: str
    failure_case: str
    rewrite: str
    rewrite_reason: str


class DocMismatch(ResultModel):
    file: str
    line: int
    label: Literal["F11"]
    label_reason: str
    # Meets FR-82 and FR-71. F11 is a fix label, so it's never a nit.
    mark: Literal["important", "pre_existing", "to_check"]
    # It has no rewrite, since a rewrite would pick which side is wrong.
    comment_says: str
    code_does: str


class DocToCheck(ResultModel):
    file: str
    line: int
    label: Literal["V1"]
    # Meets FR-82.
    mark: Literal["to_check"]
    problem: str
    what_to_check: str


class DocQuestion(ResultModel):
    file: str
    line: int
    label: Literal["V2"]
    # Meets FR-82.
    mark: Literal["to_check"]
    source_text: str
    unclear: str
    suggested_answer: str


# A list for each kind of finding, since each kind needs different fields, and a
# result can't have an optional field (CS-8).
class DocReviewerResult(ResultModel):
    status: Literal["done", "stopped"]
    reason: str
    findings: list[DocFinding]
    mismatches: list[DocMismatch]
    to_check: list[DocToCheck]
    questions: list[DocQuestion]
    dropped: list[DroppedCandidate]


def stopped_reason(result: DocReviewerResult) -> str | None:
    """Meets TR-31."""
    if result.status == "stopped":
        return f"The doc reviewer stopped, since it couldn't do a step: {result.reason}"
    return None


def doc_reviewer(
    review_target: str, *, has_parent_issue: bool
) -> RoleDefinition[DocReviewerResult]:
    return RoleDefinition(
        name=DOC_REVIEWER,
        model=OPUS,
        # Its checks are careful reading, such as finding a condition a rewrite
        # dropped, and a lower effort is more likely to miss one.
        effort="high",
        prompt=fill_sub_issue(
            reviewer_prompt("doc-reviewer.md", review_target),
            has_parent_issue=has_parent_issue,
        ),
        tools=DOC_REVIEWER_TOOLS,
        allowed_rules=DOC_REVIEWER_ALLOWED_RULES,
        turn_cap=factory_config().settings.turn_caps.doc_reviewer,
        result_model=DocReviewerResult,
        # Meets TD-410-1, since each round starts it in a new session (TR-6).
        prompt_cache_ttl="5m",
        aborts_job=stopped_reason,
    )


def fill_sub_issue(template: str, *, has_parent_issue: bool) -> str:
    """Puts the sub-issue section in the doc reviewer's prompt, or takes its
    placeholder out, with the blank line after it (TD-69)."""
    placeholder = f"{SUB_ISSUE_PLACEHOLDER}\n\n"
    if template.count(placeholder) != 1:
        message = f"The doc reviewer's prompt needs {SUB_ISSUE_PLACEHOLDER} once."
        raise ValueError(message)
    section = ""
    if has_parent_issue:
        section = without_top_comment(read_prompt("doc-reviewer-sub-issue.md"))
        section = section.rstrip("\n") + "\n\n"
    return template.replace(placeholder, section)
