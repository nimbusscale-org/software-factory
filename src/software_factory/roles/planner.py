from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from software_factory.config import factory_config
from software_factory.roles.definition import (
    CHECK_DOCS_SCRIPT,
    OPUS,
    ResultModel,
    RoleDefinition,
    read_prompt,
)

if TYPE_CHECKING:
    from software_factory.roles.workflow_tool import WorkflowTool

PLANNER = "planner"

PLANNER_TOOLS = (
    # Read, Glob and Grep read its copy: the blueprint, the specs and the code the
    # blueprint's build touches.
    "Read",
    "Glob",
    "Grep",
    # Edit and Write change the blueprint and the specs (FR-406-3, FR-406-29).
    "Edit",
    "Write",
    # Reads the head branch's history, shows its own edits, and runs the doc check
    # script on them, through the `Bash(...)` rules below.
    "Bash",
    # WebSearch and WebFetch look up what the repo doesn't hold, such as a library the
    # blueprint's build could use (TR-406-1).
    "WebSearch",
    "WebFetch",
)

# Meets TR-36 and TR-406-1. The bare `Bash` rule would allow every command, so it isn't
# here.
PLANNER_ALLOWED_RULES = (
    *(tool for tool in PLANNER_TOOLS if tool != "Bash"),
    # Read the head branch's history, such as the commit messages of the code the
    # blueprint's build touches, and the docs as they stand before its own edits
    # (FR-406-5).
    "Bash(git log:*)",
    "Bash(git show:*)",
    "Bash(git blame:*)",
    # Show its own edits to the blueprint and the specs.
    "Bash(git diff:*)",
    "Bash(git status:*)",
    # Checks its edits to the blueprint and the specs with the doc check script.
    f"Bash(python3 {CHECK_DOCS_SCRIPT}:*)",
)


@dataclass(frozen=True)
class PullRequestIssue:
    """The issue the PR closes or is part of (TD-406-5)."""

    number: int
    body: str


def planner_message(blueprint_path: str, issue: PullRequestIssue | None) -> str:
    """The message that starts the planner on the blueprint at `blueprint_path`, a path
    from the repo's root, with the PR's issue, or None when the PR names none."""
    blueprint = f"The blueprint to finish is `{blueprint_path}`."
    if issue is None:
        return f"{blueprint} The PR names no issue that it closes or is part of.\n"
    return (
        f"{blueprint}\n\n"
        f"The PR's issue is issue #{issue.number}. Its body:\n\n{issue.body}\n"
    )


class BlueprintDecision(ResultModel):
    # The text of the blueprint or the docs that the open point is in, quoted.
    about: str
    unclear: str
    decision: str


class FinishedBlueprint(ResultModel):
    """Its decisions hold what FR-406-33 lists for each one. The planner's changes are
    in its copy, not here."""

    decisions: list[BlueprintDecision]


class FindingAnswer(ResultModel):
    # The ID the finding was given to the planner with.
    finding_id: str
    taken: bool
    # Can be empty for a finding the planner took, and for a nit it declined
    # (FR-406-12).
    reason: str


class PlannerResult(ResultModel):
    # CS-8 keeps both `questions` and `blueprint`, so `status` says which one holds the
    # result. The other one is empty. `stopped` holds neither, and `reason` says which
    # step the planner couldn't do.
    status: Literal["questions", "finished", "stopped"]
    # Empty unless `status` is `stopped`.
    reason: str
    # Meets FR-406-6.
    questions: list[str]
    blueprint: FinishedBlueprint | None
    # Empty in the planner's first result, which answers no review.
    answers: list[FindingAnswer]


def aborts_job(result: PlannerResult) -> str | None:
    """Why the planner's result aborts its job, or None when it doesn't."""
    # Meets TR-31.
    if result.status == "stopped":
        return f"The {PLANNER} stopped, since it couldn't do a step: {result.reason}"
    return status_mismatch(result)


def status_mismatch(result: PlannerResult) -> str | None:
    """Why the result's `status` doesn't fit its fields, or None when it does.

    Such a result doesn't say whether the planner hands back questions or the blueprint
    as finished.
    """
    if result.status == "finished":
        if result.blueprint is None:
            return "The planner's result says the blueprint is finished, and has none."
        if result.questions:
            return (
                "The planner's result says the blueprint is finished, and has"
                " questions too."
            )
        return None
    if not any(question.strip() for question in result.questions):
        return "The planner's result says it holds questions, and has none."
    if result.blueprint is not None:
        return "The planner's result says it holds questions, and has a blueprint too."
    return None


def planner_prompt() -> str:
    return read_prompt("planner.md")


def planner(
    issue_tool: WorkflowTool, pull_request_tool: WorkflowTool
) -> RoleDefinition[PlannerResult]:
    return RoleDefinition(
        name=PLANNER,
        model=OPUS,
        effort="high",
        prompt=planner_prompt(),
        tools=PLANNER_TOOLS,
        allowed_rules=PLANNER_ALLOWED_RULES,
        turn_cap=factory_config().settings.turn_caps.planner,
        result_model=PlannerResult,
        # Meets TD-410-1, since the planner resumes its session for each answer
        # (TD-406-3).
        prompt_cache_ttl="1h",
        aborts_job=aborts_job,
        # Read issues and PRs, such as the owner's decisions in an issue, or a PR that
        # tried an approach (TD-406-2).
        workflow_tools=(issue_tool, pull_request_tool),
    )
