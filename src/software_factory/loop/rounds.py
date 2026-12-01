from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import review_diff
from software_factory.git.working_copy import commit, head
from software_factory.github.pull_request import NumberedFinding, RunRecord
from software_factory.loop.acceptance import passing_files, put_back, take
from software_factory.loop.messages import findings_message, reviewer_message
from software_factory.loop.review_list import add_review, review_entry
from software_factory.loop.reviewers import ReviewContext, reviewer_names, run_reviewers
from software_factory.roles.implementer import implementer

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.config import Settings
    from software_factory.git.command import CommitId
    from software_factory.git.review_copy import ReviewDiff
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.github.issue import Issue
    from software_factory.loop.acceptance import AcceptanceTests, TakenTests
    from software_factory.loop.reviewers import Review
    from software_factory.roles.implementer import DeclinedFinding, ImplementerResult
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
    # Each acceptance test file the implementer changed in any of its results.
    changed_acceptance_files: set[str] = field(default_factory=set)


async def work_and_rounds(context: RunContext) -> RunRecord:
    """Takes the acceptance test files, and runs them. Then runs the implementer on
    the issue (FR-2), then the rounds.

    Commits each of the implementer's results (TD-8).
    """
    acceptance = context.acceptance
    implementer_role = replace(
        implementer(() if acceptance is None else acceptance.files),
        turn_cap=context.settings.turn_caps.implementer,
    )
    copy = context.working_copy
    passed_before = None
    taken = None
    if acceptance is not None:
        taken = await take(copy, acceptance)
        passed_before = await passing_files(copy, acceptance)
    # The first review diff starts after the acceptance test files, since they
    # aren't the implementer's work (TR-3).
    diff_start = await head(copy)
    outcome = await context.runner.start(
        implementer_role, context.issue.body, copy.path
    )
    kept = Kept()
    # Meets TR-35.
    if await keep_result(copy, taken, outcome.result, kept) is None:
        message = "The implementer handed back its result without changing any file."
        raise NothingToReviewError(message)
    # Meets FR-8 and FR-10.
    for round_number in range(1, context.settings.rounds + 1):
        diff = await review_diff(copy, diff_start)
        # Meets TR-4 in the rounds after this one.
        diff_start = diff.end
        findings = await review(context, round_number, diff, kept)
        given = findings_to_give(findings)
        # Meets FR-24.
        if not given:
            break
        kept.given.update(n.finding_id for n in given)
        # Meets TD-3.
        outcome = await context.runner.resume(
            outcome, implementer_role, findings_message(given), copy.path
        )
        # Meets TR-5.
        if await keep_result(copy, taken, outcome.result, kept) is None:
            break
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
        changed_acceptance_files=(
            None
            if acceptance is None
            else [f for f in acceptance.files if f in kept.changed_acceptance_files]
        ),
    )


async def keep_result(
    copy: WorkingCopy,
    taken: TakenTests | None,
    result: ImplementerResult,
    kept: Kept,
) -> CommitId | None:
    """Keeps what the run needs from one of the implementer's results, and commits
    its changes. Hands back the commit, or None when it changed no file.

    Puts back any change to the acceptance test files first, so the commit leaves
    them as the run's first commit has them.
    """
    kept.declined.extend(result.declined)
    if taken is not None:
        kept.changed_acceptance_files.update(await put_back(copy, taken))
    return await commit(copy, result.commit_message)


def findings_to_give(findings: Sequence[NumberedFinding]) -> list[NumberedFinding]:
    """The findings the implementer gets from a round, or none (FR-23)."""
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

    def message(reviewer: str) -> str:
        # Meets TR-21: only the reviewer's own findings from earlier rounds.
        own = [n for n in kept.findings if n.finding.reviewer == reviewer]
        return reviewer_message(context.issue.body, own, declined_ids, kept.given)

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
