"""How the workflow runs the fact checker on a round's findings to check, and what it
does with the fact checker's result."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import review_copy
from software_factory.github.review_findings import FactCheck
from software_factory.loop.contract import TargetFolder, make
from software_factory.loop.messages import fact_checker_message
from software_factory.roles.fact_checker import fact_checker

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.messages import ReviewedWork
    from software_factory.loop.reviewers import ReviewContext
    from software_factory.roles.fact_checker import FactCheckerResult
    from software_factory.roles.workflow_tool import WorkflowTool


def findings_to_fact_check(
    findings: Sequence[NumberedFinding],
) -> list[NumberedFinding]:
    """The findings to check that the fact checker checks. Meets FR-110, whose
    finding label is V1 in the review rubric."""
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
    diff (TD-59, TD-63), and hands back its result."""
    user = review_context.role_users.fact_checker
    # A check copy is made the way a review copy is, since TD-63 asks the same of it.
    async with review_copy(review_context.repo, review_context.diff, user) as path:
        # Meets TR-51 and TR-52.
        await make("setup", TargetFolder(path, "the fact checker's check copy", user))
        definition = replace(
            fact_checker([n.finding_id for n in findings], issue_tool),
            turn_cap=review_context.turn_caps.fact_checker,
        )
        outcome = await review_context.runner.start(
            definition, fact_checker_message(work, findings), path, user
        )
    return outcome.result


@dataclass(frozen=True)
class CheckedFindings:
    # The round's findings, in their order, each one the fact checker marked with its
    # label and mark. None of the dropped ones is here.
    findings: list[NumberedFinding]
    # Each finding the fact checker made a dropped candidate, with its label, and
    # with the mark its review gave it.
    dropped: list[NumberedFinding]


def apply_fact_check(
    findings: Sequence[NumberedFinding], result: FactCheckerResult
) -> CheckedFindings:
    """Meets FR-113. `result` is one whose finding IDs fit the findings the fact
    checker was given.
    """
    settled = {s.finding_id: s for s in result.settled}
    kept: list[NumberedFinding] = []
    dropped: list[NumberedFinding] = []
    for numbered in findings:
        check = settled.get(numbered.finding_id)
        if check is None:
            kept.append(numbered)
            continue
        finding = replace(
            numbered.finding,
            label=check.label,
            fact_check=FactCheck(
                reviewer_label=numbered.finding.label,
                label_reason=check.label_reason,
                evidence=check.evidence,
            ),
        )
        if check.mark == "dropped":
            dropped.append(replace(numbered, finding=finding))
        else:
            kept.append(replace(numbered, finding=replace(finding, mark=check.mark)))
    return CheckedFindings(findings=kept, dropped=dropped)
