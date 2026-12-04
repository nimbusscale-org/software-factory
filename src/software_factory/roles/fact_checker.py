from collections import Counter
from typing import TYPE_CHECKING, Literal

from software_factory.config import factory_config
from software_factory.roles.definition import (
    OPUS,
    ResultModel,
    RoleDefinition,
    read_prompt,
)
from software_factory.roles.quality_reviewer import (
    review_rubric,
    without_top_comment,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from software_factory.roles.workflow_tool import WorkflowTool

FACT_CHECKER = "fact checker"

# No tool that edits, since the fact checker only reads and reports (TR-36). Each one
# is also its own permission rule.
FACT_CHECKER_TOOLS = (
    # Read, Glob and Grep read the code and docs a finding is about.
    "Read",
    "Glob",
    "Grep",
    # Reads the review diff, and runs the project's code to find out a fact.
    "Bash",
    # Find out a fact from outside the repo, such as what a service's docs say.
    "WebSearch",
    "WebFetch",
)

# Meets TR-50.
FACT_CHECKER_DENIED_RULES = (
    # The project's PRs and commits on GitHub, on each host that serves them, since a
    # `domain:` rule matches only the host it names. www.github.com is one, since web
    # fetch follows its redirect to github.com without checking these rules again.
    # Other hosts stay open, such as docs.github.com. The issue tool reads the
    # project's issues.
    "WebFetch(domain:github.com)",
    "WebFetch(domain:www.github.com)",
    "WebFetch(domain:api.github.com)",
    "WebFetch(domain:patch-diff.githubusercontent.com)",
    # No call to Claude. The rule refuses only a command that starts with `claude`, and
    # not one such as `bash -c 'claude -p ...'`, so it doesn't meet TR-50 alone.
    "Bash(claude:*)",
)


def fact_checker_prompt() -> str:
    """The fact checker's prompt, with the review rubric at its end (TD-34)."""
    return without_top_comment(read_prompt("fact-checker.md")) + "\n" + review_rubric()


def fact_checker(
    given_ids: Sequence[str], issue_tool: WorkflowTool
) -> RoleDefinition[FactCheckerResult]:
    """The fact checker, given the findings to check with `given_ids`."""
    return RoleDefinition(
        name=FACT_CHECKER,
        model=OPUS,
        effort="high",
        prompt=fact_checker_prompt(),
        tools=FACT_CHECKER_TOOLS,
        allowed_rules=FACT_CHECKER_TOOLS,
        turn_cap=factory_config().settings.turn_caps.fact_checker,
        result_model=FactCheckerResult,
        # Meets TD-410-1.
        prompt_cache_ttl="5m",
        aborts_job=aborts_job_for(given_ids),
        # Reads the project's issues, such as the one whose comments hold a decision a
        # finding turns on (TD-60). Not the PR tool, since TR-50 keeps the project's PRs
        # from the fact checker.
        workflow_tools=(issue_tool,),
        denied_rules=FACT_CHECKER_DENIED_RULES,
    )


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
