"""How a run has the fix validator check the implementer's answers to findings, or to a
fix request, and gives the implementer back what it didn't accept, with the decision
reviewer's important findings, whose answers it checks too."""

import asyncio
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import ReviewDiff, commit_with, remove_job_copy
from software_factory.git.working_copy import head, reading_repo
from software_factory.github.review_findings import FixRequestFinding
from software_factory.loop.answer_messages import FindingAnswers, given_back_message
from software_factory.loop.continued_acceptance import not_on_github
from software_factory.loop.fix_validation import (
    apply_fix_validation,
    run_fix_validator,
)
from software_factory.loop.job_list import as_json, from_json
from software_factory.loop.protected_files import changed_protected_files
from software_factory.loop.pushes import last_pushed
from software_factory.loop.review_list import add_entry
from software_factory.loop.reviewers import ResumedJobs, ReviewContext
from software_factory.loop.run_context import (
    ImplementerPrompt,
    ImplementerSession,
    checked_answer,
    session_to_carry_on,
    task_issue,
)
from software_factory.roles.fix_validator import FIX_VALIDATOR, FixValidatorResult

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Mapping, Sequence
    from pathlib import Path

    from software_factory.git.command import CommitId
    from software_factory.github.review_findings import (
        AnsweredFinding,
        NumberedFinding,
    )
    from software_factory.loop.fix_validation import FixValidated
    from software_factory.loop.kept import Kept
    from software_factory.loop.protected_files import ChangedProtectedFile
    from software_factory.loop.review_list import CheckListEntry
    from software_factory.loop.run_context import JobAnswers, RunContext
    from software_factory.roles.implementer import ImplementerResult
    from software_factory.roles.run import RoleOutcome


# Runs the decision reviewer, and hands back its important findings.
type ListedReview = Callable[[], Coroutine[None, None, list[NumberedFinding]]]

# Makes the review list's entry for a check, from the check's result and the findings
# the fix validator was given.
type CheckEntry = Callable[
    [FixValidatorResult, Sequence[AnsweredFinding]], CheckListEntry
]


@dataclass(frozen=True)
class AnsweredFindings:
    """Findings the implementer answered, whose answers the fix validator checks."""

    # Empty when there's no answer to check.
    findings: Sequence[AnsweredFinding]
    # What opens the message that gives the implementer back each finding whose answer
    # wasn't accepted.
    given_back_intro: str
    # What the implementer's job that gets that message answers.
    given_back_job: JobAnswers
    # The commit the answer starts from, or the one that `every_change` counts from.
    start: CommitId
    # The folder of the validation copy for each check of the answers, by the check's
    # place among them, from 1.
    copies: Callable[[int], Path]
    entry: CheckEntry
    # None when the decision reviewer doesn't start.
    listed_review: ListedReview | None = None
    # Whether each check gets every change from `start` to the working copy's last
    # commit, other than the acceptance test files as the run took them in, and the
    # reason for each protected file they touch that isn't one of those files
    # (TR-744-4). When it's False, a check gets only the changes of the answer it checks
    # (TR-439-1).
    every_change: bool = False


async def validate_fixes(
    context: RunContext,
    session: ImplementerSession,
    kept: Kept,
    answered: AnsweredFindings,
) -> RoleOutcome[ImplementerResult]:
    """Meets FR-440-1, FR-440-4, FR-440-5, FR-590-11 and FR-590-12. Hands back the
    implementer's last outcome."""
    outcome = session.outcome
    first, listed = await first_checks(context, kept, answered, outcome.result)
    rejected = {} if first is None else first.rejected
    given_back = (
        [] if first is None else [n for n in first.findings if n.finding_id in rejected]
    )
    if not given_back and not listed:
        return outcome
    message = given_back_message(
        given_back,
        FindingAnswers(
            declined=kept.decline_reasons(given_back), earlier_reasons=rejected
        ),
        listed,
        intro=answered.given_back_intro,
    )
    to_answer = [*given_back, *listed]
    kept.give(to_answer)
    answer_start = kept.work_end
    outcome = await checked_answer(
        context,
        session,
        kept,
        ImplementerPrompt(message, answered.given_back_job),
    )
    last = await fix_check(
        context,
        kept,
        FixCheck(
            answered,
            1 if first is None else 2,
            to_answer,
            answer_start,
            outcome.result,
            rejected,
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
    context: RunContext,
    kept: Kept,
    answered: AnsweredFindings,
    result: ImplementerResult,
) -> tuple[FixValidated | None, list[NumberedFinding]]:
    """Runs the fix validator's first check of the answers, when there's one to check,
    and the decision reviewer, when it starts. `result` is the implementer's last one.
    Hands back the check, or None when it didn't run, and the decision reviewer's
    important findings."""
    findings, listed_review = answered.findings, answered.listed_review
    try:
        # The two run at the same time, since both start once the answer passes the
        # check step (FR-440-1, FR-590-3). A job that aborts ends the run (FR-80), so
        # the task group then stops the other, since its work can't be used.
        async with asyncio.TaskGroup() as group:
            check = (
                group.create_task(
                    fix_check(
                        context,
                        kept,
                        FixCheck(answered, 1, findings, answered.start, result),
                    )
                )
                if findings
                else None
            )
            review = (
                None if listed_review is None else group.create_task(listed_review())
            )
    except ExceptionGroup as group_error:
        error = group_error.exceptions[0]
    else:
        return (
            None if check is None else check.result(),
            [] if review is None else review.result(),
        )
    # Raised outside the except block, since a raise in it needs a `from`, which would
    # replace the error's own cause.
    raise error


@dataclass(frozen=True)
class FixCheck:
    """One check of the fix validator on the implementer's answers to `findings`."""

    answered: AnsweredFindings
    # Its place among the checks of `answered`, from 1.
    place: int
    findings: Sequence[AnsweredFinding]
    # Where the changes it gets start, unless `answered.every_change` is set.
    answer_start: CommitId
    # The implementer's last result.
    result: ImplementerResult
    # As `FindingAnswers.earlier_reasons`.
    earlier_reasons: Mapping[str, str] = field(default_factory=dict)


async def changes_to_check(
    context: RunContext, kept: Kept, check: FixCheck
) -> tuple[ReviewDiff, list[ChangedProtectedFile]]:
    """The changes the check gets, and each protected file it gets the reason for."""
    if not check.answered.every_change:
        return ReviewDiff(check.answer_start, kept.work_end), []
    copy = context.working_copy
    diff = ReviewDiff(check.answered.start, await head(copy))
    changed = await changed_protected_files(
        copy, diff, context.settings.protected_files.paths, check.result
    )
    left_out = {*context.taken.files, *context.taken.deleted}
    return diff, [change for change in changed if change.file not in left_out]


async def with_taken_tests(
    context: RunContext, repo: Path, diff: ReviewDiff
) -> ReviewDiff:
    """`diff`, from the PR's last commit on GitHub, without the acceptance test files as
    a continuation took them in (TR-744-4, TD-439-3). Its new start is a commit in
    `repo`."""
    copy, taken = context.working_copy, context.taken
    pushed = last_pushed(context.jobs)
    files = await not_on_github(copy, taken, diff.start, pushed)
    return replace(
        diff, start=await commit_with(repo, diff.start, files, taken.deleted)
    )


async def fix_check(context: RunContext, kept: Kept, check: FixCheck) -> FixValidated:
    """Runs the check on the answer, and keeps it in the run folder and in `kept`. A
    check whose finish a resumed run's job list holds hands back its record."""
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
    diff, protected_files = await changes_to_check(context, kept, check)
    answers = FindingAnswers(
        kept.decline_reasons(check.findings), check.earlier_reasons, protected_files
    )
    async with reading_repo(context.working_copy) as repo:
        if check.answered.every_change:
            diff = await with_taken_tests(context, repo, diff)
        review_context = ReviewContext(
            context.runner,
            repo,
            diff,
            context.settings.turn_budgets,
            context.role_users,
            has_parent_issue=context.issue.parent is not None,
            copies=check.answered.copies(check.place),
            resumed=ResumedJobs(sessions=sessions),
            progress=context.progress,
        )
        result = await run_fix_validator(
            review_context, task_issue(context), check.findings, answers
        )
    add_entry(context.review_list, check.answered.entry(result, check.findings))
    context.jobs.finished("fix_validator", {"result": as_json(result)})
    await remove_job_copy(review_context.copies, context.role_users.fix_validator)
    validated = apply_fix_validation(check.findings, result)
    kept.update(validated.findings)
    return validated


def to_check_after_fix_check(
    answered: AnsweredFinding, reason: str, *, given_back: bool
) -> AnsweredFinding:
    """Meets FR-440-6 for a finding the fix validator gave back to the implementer
    once, as `given_back` says, and FR-590-12 for the decision reviewer's.

    Hands back a fix request as it is, since it has no mark, and its verdict holds the
    reason."""
    if isinstance(answered, FixRequestFinding):
        return answered
    finding = answered.finding
    after = (
        ", even after it gave the finding back to the implementer once"
        if given_back
        else ""
    )
    problem = (
        f"{finding.problem}\n\nThe fix validator didn't accept the implementer's"
        f" answer to it{after}.\n\nWhat to check: {reason}"
    )
    return replace(answered, finding=replace(finding, mark="to_check", problem=problem))
