from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import ReviewDiff, remove_job_copy
from software_factory.git.working_copy import reading_repo
from software_factory.github.pull_request import RunRecord
from software_factory.github.review_findings import NumberedFinding
from software_factory.loop.comment_answer import answer_comment_check
from software_factory.loop.copies import round_copies
from software_factory.loop.fact_check import (
    FactChecked,
    apply_fact_check,
    findings_to_fact_check,
    run_fact_checker,
)
from software_factory.loop.fix_checks import AnsweredRound, validate_fixes
from software_factory.loop.job_list import ROLE_JOB_KINDS, as_json, from_json
from software_factory.loop.messages import (
    ReviewedWork,
    findings_message,
    implementer_message,
    reviewer_message,
)
from software_factory.loop.review_list import add_entry, check_entry, review_entry
from software_factory.loop.reviewers import (
    REVIEWERS,
    ResumedJobs,
    ReviewContext,
    reviewer_names,
    run_reviewers,
)
from software_factory.loop.run_context import (
    ImplementerSession,
    Kept,
    checked,
    implementer_job,
    session_to_carry_on,
    task_issue,
)
from software_factory.roles.fact_checker import FACT_CHECKER, FactCheckerResult
from software_factory.roles.implementer import implementer

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence
    from pathlib import Path

    from software_factory.github.review_findings import Mark
    from software_factory.loop.reviewers import Review
    from software_factory.loop.run_context import RunContext


class NothingToReviewError(Exception):
    """The implementer's work changed no file."""


# Meets FR-458-1.
ROUND_NUMBER = 1


async def work_and_rounds(context: RunContext) -> RunRecord:
    """Runs the implementer on the issue (FR-2), then the comment check (FR-444-1),
    then the run's one round (FR-458-1).

    Commits each of the implementer's results (TD-8), and runs the check step on each
    commit (FR-162).
    """
    taken = context.taken
    implementer_role = replace(
        implementer(() if taken is None else taken.tests.files),
        turn_budget=context.settings.turn_budgets.implementer,
    )
    copy = context.working_copy
    # The review diff and the comment check start after the acceptance test files,
    # since they aren't the implementer's work (TR-3, FR-444-1).
    work_start = copy.start if taken is None else taken.first_commit
    kept = Kept(work_end=work_start)
    outcome, made = await implementer_job(
        context, kept, implementer_role, implementer_message(task_issue(context))
    )
    # Meets TR-35.
    if made is None:
        changed = "" if taken is None or not taken.changed else " but acceptance tests"
        message = (
            "The implementer handed back its result without changing any file"
            f"{changed}."
        )
        raise NothingToReviewError(message)
    outcome = await checked(context, implementer_role, outcome, kept)
    outcome = await answer_comment_check(
        context, ImplementerSession(implementer_role, outcome), kept, work_start
    )
    # Meets FR-444-6. The review diff holds the answer to the comment check too (TR-3).
    diff = ReviewDiff(work_start, kept.work_end)
    findings = await review(context, ROUND_NUMBER, diff, kept)
    given = findings_to_give(findings)
    if given:
        kept.give(given)
        outcome, made = await implementer_job(
            context,
            kept,
            ImplementerSession(implementer_role, outcome),
            findings_message(given),
        )
        # An answer that changes no file, such as one that declines each finding,
        # passed the check step already.
        if made is not None:
            outcome = await checked(context, implementer_role, outcome, kept)
        important = [n for n in given if n.finding.mark == "important"]
        outcome = await validate_fixes(
            context,
            ImplementerSession(implementer_role, outcome),
            kept,
            AnsweredRound(ROUND_NUMBER, diff.end, important),
        )
    return RunRecord(
        issue=context.issue,
        run_branch=copy.run_branch,
        run_folder_name=context.run_folder_name,
        last_result=outcome.result,
        declined=list(kept.declined.values()),
        findings=kept.counted(),
        given=frozenset(kept.given),
        reviewers=reviewer_names(REVIEWERS),
        put_back_acceptance_files=None if taken is None else taken.put_back_files(),
        starts=list(context.runner.starts),
    )


GIVEN_MARKS: frozenset[Mark] = frozenset({"important", "nit"})


def findings_to_give(findings: Sequence[NumberedFinding]) -> list[NumberedFinding]:
    """The findings the implementer gets from a round, or none (FR-23)."""
    if not any(n.finding.mark == "important" for n in findings):
        return []
    return [n for n in findings if n.finding.mark in GIVEN_MARKS]


def numbered(round_number: int, reviews: Sequence[Review]) -> list[NumberedFinding]:
    """Meets TD-12. The places follow the order of `reviews`."""
    findings = [finding for review in reviews for finding in review.findings]
    return [
        NumberedFinding(finding_id=f"R{round_number}-{place}", finding=finding)
        for place, finding in enumerate(findings, start=1)
    ]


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


def reviewed_work(context: RunContext) -> ReviewedWork:
    taken = context.taken
    return ReviewedWork(task_issue(context), () if taken is None else taken.tests.files)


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


async def check_facts(
    context: RunContext,
    round_number: int,
    review_context: ReviewContext,
    findings: list[NumberedFinding],
) -> FactChecked:
    """Runs the fact checker on the round's findings that FR-110 has it check, when
    the round has any, and applies its result to the round's findings (FR-113)."""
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
