from dataclasses import dataclass, replace
from functools import partial
from typing import TYPE_CHECKING

from software_factory.git.review_copy import ReviewDiff, remove_job_copy
from software_factory.git.working_copy import reading_repo
from software_factory.github.pull_request import RunRecord
from software_factory.loop.answer_messages import ROUND_GIVEN_BACK
from software_factory.loop.comment_answer import answer_comment_check
from software_factory.loop.copies import fix_check_copies, round_copies
from software_factory.loop.decision_review import decision_reviewer_with, listed_text
from software_factory.loop.fix_checks import AnsweredFindings, validate_fixes
from software_factory.loop.job_list import ROLE_JOB_KINDS, as_json
from software_factory.loop.listed_review import review_listed
from software_factory.loop.messages import (
    findings_message,
    implementer_message,
    reviewer_message,
)
from software_factory.loop.protected_files import changed_protected_files
from software_factory.loop.review_list import (
    add_entry,
    fix_check_entry,
    review_entry,
)
from software_factory.loop.reviewers import (
    REVIEWERS,
    ResumedJobs,
    ReviewContext,
    reviewer_names,
    run_reviewers,
)
from software_factory.loop.run_context import (
    ImplementerPrompt,
    ImplementerSession,
    Kept,
    checked,
    checked_answer,
    implementer_job,
    implementer_work_start,
    session_to_carry_on,
    task_issue,
)
from software_factory.loop.run_findings import (
    ROUND_NUMBER,
    check_facts,
    numbered,
    reviewed_work,
)
from software_factory.roles.implementer import implementer

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence
    from pathlib import Path

    from software_factory.github.review_findings import Mark, NumberedFinding
    from software_factory.loop.fix_checks import ListedReview
    from software_factory.loop.reviewers import Review, Reviewer
    from software_factory.loop.run_context import RunContext
    from software_factory.roles.implementer import ImplementerResult


class NothingToReviewError(Exception):
    """The implementer's work changed no file."""


@dataclass(frozen=True)
class IssueWork:
    """What the issue's work and its round leave."""

    session: ImplementerSession
    kept: Kept
    record: RunRecord


async def work_and_rounds(context: RunContext) -> IssueWork:
    """Runs the implementer on the issue (FR-2), then the comment check (FR-444-1),
    then the run's one round (FR-458-1), then the fix validator and the decision
    reviewer, when FR-440-1, and FR-590-3 or FR-648-2, start them.

    Commits each of the implementer's results (TD-8), and runs the check step on each
    commit (FR-162).
    """
    taken = context.taken
    implementer_role = replace(
        implementer(() if taken is None else taken.tests.files),
        turn_budget=context.settings.turn_budgets.implementer,
    )
    copy = context.working_copy
    # The review diff and the comment check start where the implementer's work does
    # (TR-3, FR-444-1).
    work_start = implementer_work_start(context)
    kept = Kept(work_end=work_start)
    outcome, made = await implementer_job(
        context,
        kept,
        implementer_role,
        ImplementerPrompt(implementer_message(task_issue(context)), "the issue's work"),
    )
    # Meets TR-35.
    if made is None:
        changed = "" if taken is None or not taken.changed else " but acceptance tests"
        message = (
            "The implementer handed back its result without changing any file"
            f"{changed}."
        )
        raise NothingToReviewError(message)
    outcome = await checked(
        context, ImplementerSession(implementer_role, outcome), kept
    )
    outcome = await answer_comment_check(
        context, ImplementerSession(implementer_role, outcome), kept, work_start
    )
    # Meets FR-444-6. The review diff holds the answer to the comment check too (TR-3).
    diff = ReviewDiff(work_start, kept.work_end)
    findings = await review(context, ROUND_NUMBER, diff, kept)
    given = findings_to_give(findings)
    important: list[NumberedFinding] = []
    if given:
        kept.give(given)
        outcome = await checked_answer(
            context,
            ImplementerSession(implementer_role, outcome),
            kept,
            ImplementerPrompt(findings_message(given), "the round's findings"),
        )
        important = [n for n in given if n.finding.mark == "important"]
    # Meets FR-590-3 and FR-648-2: the lists, and the protected files the work changes,
    # as they stand once the round gave nothing to answer, or once the answer to it
    # passed the check step.
    listed = listed_text(
        outcome.result.disagreements,
        outcome.result.decisions,
        await changed_protected_files(
            copy,
            # Not up to the copy's last commit, so a resumed run lists the same files
            # again (TD-527-2).
            ReviewDiff(work_start, kept.work_end),
            context.settings.protected_files.paths,
            outcome.result,
        ),
    )
    reviewers: tuple[Reviewer, ...] = REVIEWERS
    listed_review: ListedReview | None = None
    if listed:
        reviewers = (*REVIEWERS, decision_reviewer_with(context.issue_tool))
        # Meets TR-648-1: the run's changes up to when the decision reviewer starts.
        listed_diff = ReviewDiff(work_start, kept.work_end)
        listed_review = partial(review_listed, context, kept, listed_diff, listed)
    outcome = await validate_fixes(
        context,
        ImplementerSession(implementer_role, outcome),
        kept,
        AnsweredFindings(
            important,
            ROUND_GIVEN_BACK,
            "the fix validator's and decision reviewer's findings",
            diff.end,
            partial(fix_check_copies, context.copies, ROUND_NUMBER),
            partial(fix_check_entry, round_number=ROUND_NUMBER),
            listed_review,
        ),
    )
    # Meets FR-90.
    record = await run_record(context, kept, reviewer_names(reviewers), outcome.result)
    return IssueWork(ImplementerSession(implementer_role, outcome), kept, record)


async def run_record(
    context: RunContext, kept: Kept, reviewers: str, result: ImplementerResult
) -> RunRecord:
    """What the run keeps for its PR, up to `kept.work_end`. `reviewers` is as
    `RunRecord.reviewers`, and `result` is the implementer's last one."""
    copy, taken = context.working_copy, context.taken
    return RunRecord(
        issue=context.issue,
        run_branch=copy.run_branch,
        run_folder_name=context.run_folder_name,
        last_result=result,
        declined=list(kept.declined.values()),
        findings=kept.counted(),
        given=frozenset(kept.given),
        reviewers=reviewers,
        put_back_acceptance_files=None if taken is None else taken.changed_files(),
        starts=list(context.runner.starts),
        protected_files=await changed_protected_files(
            copy,
            ReviewDiff(implementer_work_start(context), kept.work_end),
            context.settings.protected_files.paths,
            result,
        ),
    )


GIVEN_MARKS: frozenset[Mark] = frozenset({"important", "nit"})


def findings_to_give(findings: Sequence[NumberedFinding]) -> list[NumberedFinding]:
    """The findings the implementer gets from a round, or none (FR-23)."""
    if not any(n.finding.mark == "important" for n in findings):
        return []
    return [n for n in findings if n.finding.mark in GIVEN_MARKS]


def keep_reviews(
    review_list: Path | None, round_number: int, reviews: Sequence[Review]
) -> list[NumberedFinding]:
    """Numbers the reviews' findings, and adds each review to the review list.

    Meets FR-63.
    """
    findings = numbered(round_number, reviews)
    for review in reviews:
        own = [n for n in findings if n.finding.reviewer == review.reviewer]
        add_entry(
            review_list, review_entry(round_number, review.reviewer, review.result, own)
        )
    return findings


def keep_round_reviews(
    context: RunContext,
    round_number: int,
    reviews: Sequence[Review],
    finished: Collection[str],
) -> list[NumberedFinding]:
    """Numbers the reviews' findings, and adds each review that isn't in `finished` to
    the review list (FR-63), followed by its finish in the job list. `finished` holds
    the name of each reviewer whose finish a resumed run's job list holds."""
    findings = numbered(round_number, reviews)
    for review in reviews:
        if review.reviewer in finished:
            continue
        own = [n for n in findings if n.finding.reviewer == review.reviewer]
        add_entry(
            context.review_list,
            review_entry(round_number, review.reviewer, review.result, own),
        )
    for review in reviews:
        if review.reviewer not in finished:
            kind = ROLE_JOB_KINDS[review.reviewer]
            context.jobs.finished(kind, {"result": as_json(review.result)})
    return findings


def resumed_reviews(context: RunContext) -> ResumedJobs:
    """Each review of the round whose finish a resumed run's job list holds, and the
    session each other reviewer carries on."""
    finished: dict[str, Review] = {}
    sessions: dict[str, str] = {}
    for reviewer in REVIEWERS:
        kind = ROLE_JOB_KINDS[reviewer.name]
        job = context.jobs.next_job(kind)
        if job.handed_back is not None:
            finished[reviewer.name] = reviewer.recorded(job.handed_back.get("result"))
        elif (session := session_to_carry_on(context.runner, job)) is not None:
            context.jobs.carried_on(kind)
            sessions[reviewer.name] = session
    return ResumedJobs(finished, sessions)


async def review(
    context: RunContext, round_number: int, diff: ReviewDiff, kept: Kept
) -> list[NumberedFinding]:
    """Runs the round's review, with every reviewer, then the fact checker when a
    finding needs it, and keeps the round's findings with the fact checker's marks.
    Hands back the ones FR-113 counts as findings."""
    # Meets TR-21. The check step passed on the work before the round started (FR-162,
    # FR-164).
    message = reviewer_message(reviewed_work(context), checks_passed=True)
    resumed = resumed_reviews(context)
    async with reading_repo(context.working_copy) as repo:
        review_context = ReviewContext(
            context.runner,
            repo,
            diff,
            context.settings.turn_budgets,
            context.role_users,
            has_parent_issue=context.issue.parent is not None,
            copies=round_copies(context.copies, round_number),
            resumed=resumed,
            progress=context.progress,
        )
        # Each review whose finish the round writes.
        written: list[Review] = []

        def keep(reviews: list[Review]) -> list[NumberedFinding]:
            written.extend(r for r in reviews if r.reviewer not in resumed.finished)
            return keep_round_reviews(
                context, round_number, reviews, resumed.finished.keys()
            )

        try:
            findings = await run_reviewers(
                review_context, REVIEWERS, lambda _: message, keep
            )
        finally:
            # Only once their finishes are in the job list, so a stop before then
            # leaves the copy of each review the job list has no finish for.
            for review in written:
                reviewer = next(r for r in REVIEWERS if r.name == review.reviewer)
                await remove_job_copy(
                    review_context.copies, reviewer.user(context.role_users)
                )
        checked = await check_facts(context, round_number, review_context, findings)
    kept.findings.extend(checked.findings)
    kept.dropped.update(checked.dropped)
    return checked.counted()
