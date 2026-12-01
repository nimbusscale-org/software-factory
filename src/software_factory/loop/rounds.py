from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import review_diff
from software_factory.git.working_copy import commit, head
from software_factory.github.pull_request import NumberedFinding, RunRecord
from software_factory.loop.acceptance import (
    failing_on_work,
    passing_before_work,
    take,
)
from software_factory.loop.messages import (
    ReviewedWork,
    reviewer_message,
    round_message,
)
from software_factory.loop.review_list import add_review, review_entry
from software_factory.loop.reviewers import ReviewContext, reviewer_names, run_reviewers
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.config import Settings
    from software_factory.git.review_copy import ReviewDiff
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.github.issue import Issue
    from software_factory.github.pull_request import FailingFile
    from software_factory.loop.acceptance import AcceptanceTests
    from software_factory.loop.reviewers import Review
    from software_factory.roles.implementer import DeclinedFinding
    from software_factory.roles.run import RoleRunner


class NothingToReviewError(Exception):
    """The implementer's work changed no file."""


@dataclass(frozen=True)
class RunContext:
    issue: Issue
    working_copy: WorkingCopy
    settings: Settings
    runner: RoleRunner
    run_folder_name: str
    # The run folder's list of reviews (FR-63).
    review_list: Path | None
    # None when the issue has no acceptance test files.
    acceptance: AcceptanceTests | None


@dataclass
class Kept:
    """What a run keeps from its rounds, for the reviews after them and for its PR."""

    findings: list[NumberedFinding] = field(default_factory=list)
    # From every one of the implementer's results (TD-5).
    declined: list[DeclinedFinding] = field(default_factory=list)
    # The IDs of the findings the workflow gave the implementer.
    given: set[str] = field(default_factory=set)


async def work_and_rounds(context: RunContext) -> RunRecord:
    """Takes the acceptance test files, and runs them. Then runs the implementer on
    the issue (FR-2), then the rounds.

    Commits each of the implementer's results (TD-8), and runs the acceptance test
    files on each commit.
    """
    implementer = replace(IMPLEMENTER, turn_cap=context.settings.turn_caps.implementer)
    copy = context.working_copy
    passed_before = None
    if context.acceptance is not None:
        await take(copy, context.acceptance)
        passed_before = await passing_before_work(copy, context.acceptance)
    # The first review diff starts after the acceptance test files, since they
    # aren't the implementer's work (TR-3).
    diff_start = await head(copy)
    outcome = await context.runner.start(implementer, context.issue.body, copy.path)
    kept = Kept()
    kept.declined.extend(outcome.result.declined)
    # Meets TR-35.
    if await commit(copy, outcome.result.commit_message) is None:
        message = "The implementer handed back its result without changing any file."
        raise NothingToReviewError(message)
    failing_files = await failing_after_result(context)
    # Meets FR-8 and FR-10.
    for round_number in range(1, context.settings.rounds + 1):
        diff = await review_diff(copy, diff_start)
        # Meets TR-4 in the rounds after this one.
        diff_start = diff.end
        findings = await review(context, round_number, diff, kept)
        given = findings_to_give(findings)
        # Meets FR-103.
        if not given and not failing_files:
            break
        kept.given.update(n.finding_id for n in given)
        # Meets TD-3 and FR-70.
        outcome = await context.runner.resume(
            outcome, implementer, round_message(given, failing_files), copy.path
        )
        kept.declined.extend(outcome.result.declined)
        # Meets TR-5. The acceptance test files aren't run again, since the work
        # they ran on is the same.
        if await commit(copy, outcome.result.commit_message) is None:
            break
        failing_files = await failing_after_result(context)
    return RunRecord(
        issue=context.issue,
        run_branch=copy.run_branch,
        run_folder_name=context.run_folder_name,
        last_result=outcome.result,
        declined=kept.declined,
        findings=kept.findings,
        given=frozenset(kept.given),
        reviewers=reviewer_names(),
        passed_before=passed_before,
        failing=None if context.acceptance is None else failing_files,
    )


async def failing_after_result(context: RunContext) -> list[FailingFile]:
    """Each acceptance test file that fails on the implementer's committed result."""
    if context.acceptance is None:
        return []
    return await failing_on_work(context.working_copy, context.acceptance)


def findings_to_give(findings: Sequence[NumberedFinding]) -> list[NumberedFinding]:
    """The findings the implementer gets from a round, or none (FR-23, FR-106)."""
    if not any(n.finding.mark == "important" for n in findings):
        return []
    return [n for n in findings if n.finding.mark in {"important", "nit"}]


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
        add_review(
            review_list, review_entry(round_number, review.reviewer, review.result, own)
        )
    return findings


async def review(
    context: RunContext, round_number: int, diff: ReviewDiff, kept: Kept
) -> list[NumberedFinding]:
    """Runs the round's review, with every reviewer, and keeps its findings."""
    declined_ids = {declined.finding_id for declined in kept.declined}
    acceptance = context.acceptance
    work = ReviewedWork(
        context.issue.body, () if acceptance is None else acceptance.files
    )

    def message(reviewer: str) -> str:
        # Meets TR-21: only the reviewer's own findings from earlier rounds.
        own = [n for n in kept.findings if n.finding.reviewer == reviewer]
        return reviewer_message(work, own, declined_ids, kept.given)

    review_context = ReviewContext(
        context.runner,
        context.working_copy.path,
        diff,
        context.settings.turn_caps,
    )
    findings = await run_reviewers(
        review_context,
        message,
        lambda reviews: keep_reviews(context.review_list, round_number, reviews),
    )
    kept.findings.extend(findings)
    return findings
