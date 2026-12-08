"""How a run has the fix validator check the implementer's answers to its last
round's important findings, and to the decision reviewer's, and gives the implementer
back what it didn't accept."""

import asyncio
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import ReviewDiff, remove_job_copy
from software_factory.git.working_copy import reading_repo
from software_factory.loop.copies import fix_check_copies
from software_factory.loop.fix_validation import (
    apply_fix_validation,
    run_fix_validator,
)
from software_factory.loop.job_list import as_json, from_json
from software_factory.loop.messages import FindingAnswers, given_back_message
from software_factory.loop.review_list import add_entry, fix_check_entry
from software_factory.loop.reviewers import ResumedJobs, ReviewContext
from software_factory.loop.run_context import (
    ImplementerSession,
    checked,
    implementer_job,
    session_to_carry_on,
    task_issue,
)
from software_factory.roles.fix_validator import FIX_VALIDATOR, FixValidatorResult

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine

    from software_factory.git.command import CommitId
    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.fix_validation import FixValidated
    from software_factory.loop.run_context import Kept, RunContext
    from software_factory.roles.implementer import ImplementerResult
    from software_factory.roles.run import RoleOutcome


@dataclass(frozen=True)
class AnsweredRound:
    """A round whose findings the implementer answered."""

    # The work the round reviewed, which the answer starts from.
    reviewed: CommitId
    important: list[NumberedFinding]


# Runs the decision reviewer's review, and hands back its findings, as the run counts
# them (FR-113).
type DecisionReview = Callable[[], Coroutine[object, None, list[NumberedFinding]]]


@dataclass(frozen=True)
class AfterRound:
    """What follows the run's round."""

    round_number: int
    # None when the round gave the implementer no finding to answer.
    answered: AnsweredRound | None
    # None when the decision reviewer doesn't start.
    decision_review: DecisionReview | None


async def validate_fixes(
    context: RunContext, session: ImplementerSession, kept: Kept, after: AfterRound
) -> RoleOutcome[ImplementerResult]:
    """Meets FR-440-1, FR-440-4, FR-440-5, FR-590-11 and FR-590-12. Hands back the
    implementer's last outcome."""
    round_number = after.round_number
    first, decision_findings = await first_checks(context, kept, after)
    rejected = {} if first is None else first.rejected
    given_back = (
        [] if first is None else [n for n in first.findings if n.finding_id in rejected]
    )
    decision_important = [n for n in decision_findings if n.finding.mark == "important"]
    to_answer = given_back + decision_important
    outcome = session.outcome
    if not to_answer:
        return outcome
    earlier = FindingAnswers(
        declined=kept.decline_reasons(given_back), earlier_reasons=rejected
    )
    kept.give(to_answer)
    answer_start = kept.work_end
    outcome, made = await implementer_job(
        context,
        kept,
        ImplementerSession(session.role, outcome),
        given_back_message(given_back, earlier, decision_important),
    )
    # An answer that changes no file, such as one that declines each finding, passed
    # the check step already.
    if made is not None:
        outcome = await checked(context, session.role, outcome, kept)
    last = await fix_check(
        context,
        kept,
        FixCheck(
            round_number,
            1 if first is None else 2,
            to_answer,
            answer_start,
            FindingAnswers(
                declined=kept.decline_reasons(to_answer), earlier_reasons=rejected
            ),
        ),
    )
    kept.update(
        [
            to_check_after_fix_check(
                n, last.rejected[n.finding_id], given_back=n.finding_id in rejected
            )
            if n.finding_id in last.rejected
            else n
            for n in last.findings
        ]
    )
    return outcome


async def first_checks(
    context: RunContext, kept: Kept, after: AfterRound
) -> tuple[FixValidated | None, list[NumberedFinding]]:
    """Runs the fix validator's first check of the round's answer, and the decision
    reviewer's review, each one that `after` holds. Hands back the check, or None, and
    the decision reviewer's findings."""
    answered, decision_review = after.answered, after.decision_review
    # They run at the same time, since FR-590-3 starts the decision reviewer when the
    # answer passes the check step, as FR-440-1 starts the first check. When one
    # aborts, which ends the run, the task group stops the other, since its work can't
    # be used.
    try:
        async with asyncio.TaskGroup() as group:
            first: asyncio.Task[FixValidated] | None = None
            if answered is not None:
                first = group.create_task(
                    fix_check(
                        context,
                        kept,
                        FixCheck(
                            after.round_number,
                            1,
                            answered.important,
                            answered.reviewed,
                            FindingAnswers(
                                declined=kept.decline_reasons(answered.important)
                            ),
                        ),
                    )
                )
            reviewed: asyncio.Task[list[NumberedFinding]] | None = None
            if decision_review is not None:
                reviewed = group.create_task(decision_review())
    except ExceptionGroup as group_error:
        # When both end the run together, the first one's reason is enough to end it.
        error = group_error.exceptions[0]
    else:
        return (
            None if first is None else first.result(),
            [] if reviewed is None else reviewed.result(),
        )
    # Raised outside the except block, since a raise in it needs a `from`, which would
    # replace the error's own cause.
    raise error


@dataclass(frozen=True)
class FixCheck:
    """One check of the fix validator on the implementer's `answers` to `findings`."""

    round_number: int
    # Its place among the fix validator's checks of the answers after the round, from 1.
    check_number: int
    findings: list[NumberedFinding]
    # The commit the answer starts from.
    start: CommitId
    answers: FindingAnswers


async def fix_check(context: RunContext, kept: Kept, check: FixCheck) -> FixValidated:
    """Runs the check on the answer, which ends at `kept.work_end`, and keeps it in the
    run folder and in `kept`. A check whose finish a
    resumed run's job list holds hands back its record."""
    job = context.jobs.next_job("fix_validator")
    if job.handed_back is not None:
        result = from_json(FixValidatorResult, job.handed_back.get("result"))
        validated = apply_fix_validation(check.findings, result)
        kept.update(validated.findings)
        return validated
    session = session_to_carry_on(context.runner, job)
    sessions = {} if session is None else {FIX_VALIDATOR: session}
    if session is not None:
        context.jobs.carried_on("fix_validator")
    diff = ReviewDiff(check.start, kept.work_end)
    async with reading_repo(context.working_copy) as repo:
        review_context = ReviewContext(
            context.runner,
            repo,
            diff,
            context.settings.turn_budgets,
            context.role_users,
            has_parent_issue=context.issue.parent is not None,
            copies=fix_check_copies(
                context.copies, check.round_number, check.check_number
            ),
            resumed=ResumedJobs(sessions=sessions),
        )
        result = await run_fix_validator(
            review_context, task_issue(context), check.findings, check.answers
        )
    add_entry(
        context.review_list, fix_check_entry(check.round_number, result, check.findings)
    )
    context.jobs.finished("fix_validator", {"result": as_json(result)})
    await remove_job_copy(review_context.copies, context.role_users.fix_validator)
    validated = apply_fix_validation(check.findings, result)
    kept.update(validated.findings)
    return validated


def to_check_after_fix_check(
    numbered: NumberedFinding, reason: str, *, given_back: bool
) -> NumberedFinding:
    """Meets FR-440-6 and FR-590-12. `given_back` says whether the fix validator gave
    the finding back to the implementer (FR-440-4)."""
    finding = numbered.finding
    once = (
        ", even after it gave the finding back to the implementer once"
        if given_back
        else ""
    )
    problem = (
        f"{finding.problem}\n\nThe fix validator didn't accept the implementer's"
        f" answer to it{once}.\n\nWhat to check: {reason}"
    )
    return replace(numbered, finding=replace(finding, mark="to_check", problem=problem))
