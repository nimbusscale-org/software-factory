from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import review_diff
from software_factory.git.working_copy import head, reading_repo
from software_factory.github.pull_request import RunRecord
from software_factory.github.review_findings import NumberedFinding
from software_factory.loop.comment_check import add_flagged, check_comments
from software_factory.loop.fact_check import (
    FactChecked,
    apply_fact_check,
    findings_to_fact_check,
    run_fact_checker,
)
from software_factory.loop.fix_checks import AnsweredRound, validate_fixes
from software_factory.loop.messages import (
    ReviewedWork,
    comment_check_message,
    findings_message,
    implementer_message,
    reviewer_message,
)
from software_factory.loop.review_list import add_entry, check_entry, review_entry
from software_factory.loop.reviewers import (
    REVIEWERS,
    ReviewContext,
    reviewer_names,
    run_reviewers,
)
from software_factory.loop.run_context import (
    ImplementerSession,
    Kept,
    checked,
    keep_result,
    task_issue,
)
from software_factory.roles.implementer import implementer

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.git.command import CommitId
    from software_factory.git.review_copy import ReviewDiff
    from software_factory.github.review_findings import Mark
    from software_factory.loop.reviewers import Review
    from software_factory.loop.run_context import RunContext
    from software_factory.roles.implementer import ImplementerResult
    from software_factory.roles.run import RoleOutcome


class NothingToReviewError(Exception):
    """The implementer's work changed no file."""


# Meets FR-458-1.
ROUND_NUMBER = 1


async def work_and_rounds(context: RunContext) -> RunRecord:
    """Runs the implementer on the issue (FR-2), then the comment check (FR-562-1),
    then the run's one round (FR-458-1).

    Commits each of the implementer's results (TD-8), and runs the check step on each
    commit (FR-162).
    """
    taken = context.taken
    implementer_role = replace(
        implementer(() if taken is None else taken.tests.files),
        turn_cap=context.settings.turn_caps.implementer,
    )
    copy = context.working_copy
    # The review diff and the comment check's diff start after the acceptance test
    # files, since they aren't the implementer's work (TR-3, FR-562-1).
    work_start = await head(copy)
    outcome = await context.runner.start(
        implementer_role, implementer_message(task_issue(context)), copy.path, copy.user
    )
    kept = Kept()
    # Meets TR-35.
    if await keep_result(copy, taken, outcome.result, kept) is None:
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
    # Meets FR-562-6. The diff starts at `work_start`, so the round reviews the
    # implementer's answer to the comment check too.
    diff = await review_diff(copy, work_start)
    findings = await review(context, ROUND_NUMBER, diff, kept)
    given = findings_to_give(findings)
    if given:
        kept.give(given)
        # Meets TD-3.
        outcome = await context.runner.resume(
            outcome, implementer_role, findings_message(given), copy.path
        )
        # An answer that changes no file, such as one that declines each finding,
        # passed the check step already.
        if await keep_result(copy, taken, outcome.result, kept) is not None:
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
        changed_acceptance_files=None if taken is None else taken.changed_files(),
    )


async def answer_comment_check(
    context: RunContext, session: ImplementerSession, kept: Kept, work_start: CommitId
) -> RoleOutcome[ImplementerResult]:
    """Runs the comment check on the implementer's work on the issue (FR-562-1), and
    gives the implementer what it flagged (FR-562-4). Hands back the outcome of the
    implementer's last result."""
    copy = context.working_copy
    async with reading_repo(copy) as repo:
        flagged = await check_comments(
            context.comment_check_query, repo, work_start, await head(copy)
        )
    add_flagged(context.flagged_comments, flagged)
    outcome = session.outcome
    if not flagged:
        return outcome
    # Meets TD-3.
    outcome = await context.runner.resume(
        outcome, session.role, comment_check_message(flagged), copy.path
    )
    # The flags have no IDs, so a decline in the answer names no finding, and would
    # otherwise reach the PR as a declined finding (FR-562-5).
    declined = dict(kept.declined)
    # An answer that changes no file passed the check step already.
    if await keep_result(copy, context.taken, outcome.result, kept) is not None:
        outcome = await checked(context, session.role, outcome, kept)
    kept.declined = declined
    return outcome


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


def reviewed_work(context: RunContext) -> ReviewedWork:
    taken = context.taken
    return ReviewedWork(task_issue(context), () if taken is None else taken.tests.files)


async def review(
    context: RunContext, round_number: int, diff: ReviewDiff, kept: Kept
) -> list[NumberedFinding]:
    """Runs the round's review, with every reviewer, then the fact checker when a
    finding needs it, and keeps the round's findings with the fact checker's marks.
    Hands back the ones FR-113 counts as findings."""
    # Meets TR-21. The check step passed on the work before the round started (FR-162,
    # FR-164).
    message = reviewer_message(reviewed_work(context), checks_passed=True)

    async with reading_repo(context.working_copy) as repo:
        review_context = ReviewContext(
            context.runner,
            repo,
            diff,
            context.settings.turn_caps,
            context.role_users,
            has_parent_issue=context.issue.parent is not None,
        )
        findings = await run_reviewers(
            review_context,
            REVIEWERS,
            lambda _: message,
            lambda reviews: keep_reviews(context.review_list, round_number, reviews),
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
    result = await run_fact_checker(
        review_context, reviewed_work(context), given, context.issue_tool
    )
    # Meets FR-63.
    add_entry(context.review_list, check_entry(round_number, result, given))
    return apply_fact_check(findings, result)
