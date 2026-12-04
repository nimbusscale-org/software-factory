from typing import TYPE_CHECKING, Literal

from software_factory.config import factory_config
from software_factory.roles.definition import (
    FACTORY_PLUGIN,
    OPUS,
    ResultModel,
    RoleDefinition,
    read_prompt,
)
from software_factory.roles.quality_reviewer import without_top_comment

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.roles.workflow_tool import WorkflowTool

PLANNER = "planner"

STANDARDS_FOLDER = FACTORY_PLUGIN / "skills" / "standards"

PLANNER_TOOLS = (
    # Read, Glob and Grep read and search its copy: the issue's docs, code and tests.
    "Read",
    "Glob",
    "Grep",
    # Edit makes the plan's edits to the specs, and to each doc that restates a spec
    # item it changes (FR-134), and changes its own acceptance test files.
    "Edit",
    # Write writes its acceptance tests, each in a new file (FR-136).
    "Write",
    # Reads the default branch's history, shows the planner's own edits and new files,
    # runs its acceptance test files, and runs the doc and test check scripts, through
    # the `Bash(...)` rules below.
    "Bash",
    # WebSearch and WebFetch look up what the repo doesn't hold, such as a library the
    # issue's work could use (TR-55).
    "WebSearch",
    "WebFetch",
)

# Meets TR-36 and TR-55. The bare `Bash` rule would allow every command, so it isn't
# here.
PLANNER_ALLOWED_RULES = (
    *(tool for tool in PLANNER_TOOLS if tool != "Bash"),
    # Read the default branch's history, such as the commit messages of the code the
    # issue's work touches (TR-55).
    "Bash(git log:*)",
    "Bash(git show:*)",
    "Bash(git blame:*)",
    # Show its own edits to the specs, and the files it added.
    "Bash(git diff:*)",
    "Bash(git status:*)",
    # Runs each of its acceptance test files on its own, to see it fail before the
    # work, as the factory standards ask.
    "Bash(make test:*)",
    # Run the doc check script on its edits to the specs, and the test check script on
    # its acceptance tests, as the factory standards ask.
    f"Bash(python3 {STANDARDS_FOLDER / 'check_docs.py'}:*)",
    f"Bash(python3 {STANDARDS_FOLDER / 'check_tests.py'}:*)",
)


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


def status_mismatch(result: PlannerResult) -> str | None:
    """Why the result's `status` doesn't fit its fields, or None when it does.

    Such a result doesn't say whether the planner hands back questions or a plan, so
    its job aborts.
    """
    if result.status == "plan":
        if result.plan is None:
            return "The planner's result says it holds a plan, and has none."
        if result.questions:
            return "The planner's result says it holds a plan, and has questions too."
        return None
    if not result.questions:
        return "The planner's result says it holds questions, and has none."
    if result.plan is not None:
        return "The planner's result says it holds questions, and has a plan too."
    return None


def planner_prompt() -> str:
    return without_top_comment(read_prompt("planner.md"))


def planner(
    issue_tool: WorkflowTool,
    pull_request_tool: WorkflowTool,
    acceptance_test_files: Sequence[str],
) -> RoleDefinition[PlannerResult]:
    """The planner of an issue with these acceptance test files, which may be none.

    Each file is a path from the root of the repo.
    """
    return RoleDefinition(
        name=PLANNER,
        model=OPUS,
        # The owner wants it to be the most capable role, since it decides how the
        # issue's work fits within the greater project.
        effort="xhigh",
        prompt=planner_prompt(),
        tools=PLANNER_TOOLS,
        allowed_rules=PLANNER_ALLOWED_RULES,
        turn_cap=factory_config().settings.turn_caps.planner,
        result_model=PlannerResult,
        aborts_job=status_mismatch,
        # Meets FR-136.
        acceptance_test_files=tuple(acceptance_test_files),
        wrong_test_advice=(
            "When you think a test in it is wrong, say so in your plan's `approach`,"
            " or in a question when you hand back questions, with your reason."
        ),
        # Read issues and PRs, such as an upcoming issue the work has to fit, or a PR
        # that tried an approach (TD-66).
        workflow_tools=(issue_tool, pull_request_tool),
    )
