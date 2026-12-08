"""How the workflow runs the fact checker on the findings to check of a round, or of the
decision reviewer's review, and what it does with the fact checker's result."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import remove_job_copy
from software_factory.github.review_findings import FactCheck
from software_factory.loop.contract import TargetFolder, make
from software_factory.loop.job_list import as_json, from_json
from software_factory.loop.messages import fact_checker_message
from software_factory.loop.review_list import add_entry, check_entry
from software_factory.loop.reviewers import ResumedJobs, job_copy
from software_factory.loop.run_context import reviewed_work, session_to_carry_on
from software_factory.roles.fact_checker import (
    FACT_CHECKER,
    FactCheckerResult,
    fact_checker,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.messages import ReviewedWork
    from software_factory.loop.reviewers import ReviewContext
    from software_factory.loop.run_context import RunContext
    from software_factory.roles.workflow_tool import WorkflowTool


def findings_to_fact_check(
    findings: Sequence[NumberedFinding],
) -> list[NumberedFinding]:
    """Meets FR-601-1. V1 is the review rubric's label for a finding that turns on a
    fact outside the repo."""
    return [
        n for n in findings if n.finding.mark == "to_check" and n.finding.label == "V1"
    ]


async def run_fact_checker(
    review_context: ReviewContext,
    work: ReviewedWork,
    findings: Sequence[NumberedFinding],
    issue_tool: WorkflowTool,
) -> FactCheckerResult:
    """Runs the fact checker on `findings`, in a check copy of its own of the review
    diff (TD-59, TD-601-2), and hands back its result."""
    user = review_context.role_users.fact_checker
    session = review_context.resumed.sessions.get(FACT_CHECKER)
    # A check copy is made the way a review copy is, since TD-601-2 asks the same of it.
    async with job_copy(review_context, user, session) as path:
        # Meets TR-526-1 and TR-52.
        await make("setup", TargetFolder(path, "the fact checker's check copy", user))
        definition = replace(
            fact_checker([n.finding_id for n in findings], issue_tool),
            turn_budget=review_context.turn_budgets.fact_checker,
        )
        message = fact_checker_message(work, findings)
        runner = review_context.runner
        if session is None:
            outcome = await runner.start(definition, message, path, user)
        else:
            outcome = await runner.carry_on(definition, message, path, user, session)
    return outcome.result


@dataclass(frozen=True)
class FactChecked:
    """A review's findings after the fact checker's check."""

    # In their order, each one the fact checker marked with its label and mark, and
    # each one it made a dropped candidate as its review reported it.
    findings: list[NumberedFinding]
    # The IDs of the ones it made dropped candidates.
    dropped: frozenset[str]

    def counted(self) -> list[NumberedFinding]:
        """The findings, with each dropped one left out, since it counts as its
        review's dropped candidate (FR-113), which the run folder keeps (FR-63)."""
        return [n for n in self.findings if n.finding_id not in self.dropped]


def apply_fact_check(
    findings: Sequence[NumberedFinding], result: FactCheckerResult
) -> FactChecked:
    """Meets FR-113. `result` is one whose finding IDs fit the findings the fact
    checker was given."""
    settled = {s.finding_id: s for s in result.settled}
    kept: list[NumberedFinding] = []
    for numbered in findings:
        check = settled.get(numbered.finding_id)
        if check is None or check.mark == "dropped":
            kept.append(numbered)
            continue
        finding = replace(
            numbered.finding,
            label=check.label,
            mark=check.mark,
            fact_check=FactCheck(
                reviewer_label=numbered.finding.label,
                label_reason=check.label_reason,
                evidence=check.evidence,
            ),
        )
        kept.append(replace(numbered, finding=finding))
    dropped = frozenset(s.finding_id for s in result.settled if s.mark == "dropped")
    return FactChecked(kept, dropped)


async def check_facts(
    context: RunContext,
    round_number: int,
    review_context: ReviewContext,
    findings: list[NumberedFinding],
) -> FactChecked:
    """Runs the fact checker on the findings that FR-601-1 has it check, when
    `findings` has any, and applies its result to `findings` (FR-113)."""
    given = findings_to_fact_check(findings)
    if not given:
        return FactChecked(findings, frozenset())
    job = context.jobs.next_job("fact_checker")
    if job.handed_back is not None:
        result = from_json(FactCheckerResult, job.handed_back.get("result"))
        return apply_fact_check(findings, result)
    session = session_to_carry_on(context.runner, job)
    sessions = {} if session is None else {FACT_CHECKER: session}
    if session is not None:
        context.jobs.carried_on("fact_checker")
    result = await run_fact_checker(
        replace(review_context, resumed=ResumedJobs(sessions=sessions)),
        reviewed_work(context),
        given,
        context.issue_tool,
    )
    # Meets FR-63.
    add_entry(context.review_list, check_entry(round_number, result, given))
    context.jobs.finished("fact_checker", {"result": as_json(result)})
    await remove_job_copy(review_context.copies, context.role_users.fact_checker)
    return apply_fact_check(findings, result)
