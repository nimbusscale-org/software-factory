from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import review_diff
from software_factory.git.working_copy import commit, head, reading_repo
from software_factory.github.pull_request import RunRecord
from software_factory.github.review_findings import NumberedFinding
from software_factory.loop.acceptance import put_back
from software_factory.loop.check_step import (
    CheckStepError,
    check_step,
    ending_reason,
    retry_message,
)
from software_factory.loop.fact_check import (
    FactChecked,
    apply_fact_check,
    findings_to_fact_check,
    run_fact_checker,
)
from software_factory.loop.messages import (
    EarlierOutcomes,
    ReviewedWork,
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
from software_factory.roles.implementer import implementer

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.config import Settings
    from software_factory.git.command import CommitId
    from software_factory.git.review_copy import ReviewDiff
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.github.issue import Issue
    from software_factory.github.review_findings import Mark
    from software_factory.loop.acceptance import TakenTests
    from software_factory.loop.reviewers import Review
    from software_factory.role_users import RoleUsers
    from software_factory.roles.definition import RoleDefinition
    from software_factory.roles.implementer import DeclinedFinding, ImplementerResult
    from software_factory.roles.run import RoleOutcome, RoleRunner
    from software_factory.roles.workflow_tool import WorkflowTool


class NothingToReviewError(Exception):
    """The implementer's work changed no file."""


# How many times a result that fails the check step goes back to the implementer
# (FR-163).
CHECK_STEP_TRIES = 2


@dataclass(frozen=True)
class RunContext:
    issue: Issue
    working_copy: WorkingCopy
    settings: Settings
    runner: RoleRunner
    role_users: RoleUsers
    run_folder_name: str
    # The run folder's list of reviews (FR-63).
    review_list: Path | None
    # The acceptance test files, once the run has committed them, or None when the
    # issue has none.
    taken: TakenTests | None
    # The body of the issue's plan comment, or None when the issue has none.
    plan_comment: str | None
    # Given to the fact checker.
    issue_tool: WorkflowTool
    # The folder of the factory plugin, which holds the doc check script.
    factory_plugin: Path


@dataclass
class Kept:
    """What a run keeps from its rounds, for the reviews after them and for its PR."""

    # As `FactChecked.findings` holds them, for every round.
    findings: list[NumberedFinding] = field(default_factory=list)
    # From every one of the implementer's results (TD-5).
    declined: list[DeclinedFinding] = field(default_factory=list)
    # The IDs of the findings the workflow gave the implementer.
    given: set[str] = field(default_factory=set)
    # The IDs of the findings the fact checker made dropped candidates.
    dropped: set[str] = field(default_factory=set)

    def counted(self) -> list[NumberedFinding]:
        """The findings, with each dropped one left out (FR-113)."""
        return [n for n in self.findings if n.finding_id not in self.dropped]


async def work_and_rounds(context: RunContext) -> RunRecord:
    """Runs the implementer on the issue (FR-2), and its plan when it has one
    (FR-154), then the rounds.

    Commits each of the implementer's results (TD-8), and runs the check step on each
    commit (FR-162).
    """
    taken = context.taken
    implementer_role = replace(
        implementer(
            () if taken is None else taken.tests.files,
            has_plan=context.plan_comment is not None,
        ),
        turn_cap=context.settings.turn_caps.implementer,
    )
    copy = context.working_copy
    # The first review diff starts after the acceptance test files, since they
    # aren't the implementer's work (TR-3).
    work_start = await head(copy)
    diff_start = work_start
    outcome = await context.runner.start(
        implementer_role,
        implementer_message(context.issue.body, context.plan_comment),
        copy.path,
        copy.user,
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
    # Meets FR-8 and FR-10.
    for round_number in range(1, context.settings.rounds + 1):
        # Meets TD-28 and TD-63.
        earlier_work_start = None if round_number == 1 else work_start
        diff = await review_diff(copy, diff_start, earlier_work_start)
        # Meets TR-4 in the rounds after this one.
        diff_start = diff.end
        findings = await review(context, round_number, diff, kept)
        given = findings_to_give(findings)
        # Meets FR-107.
        if not given:
            break
        kept.given.update(n.finding_id for n in given)
        # Meets TD-3.
        outcome = await context.runner.resume(
            outcome, implementer_role, findings_message(given), copy.path
        )
        # Meets TR-5. The check step doesn't run again, since the work it passed is
        # the same.
        if await keep_result(copy, taken, outcome.result, kept) is None:
            break
        outcome = await checked(context, implementer_role, outcome, kept)
    return RunRecord(
        issue=context.issue,
        run_branch=copy.run_branch,
        run_folder_name=context.run_folder_name,
        last_result=outcome.result,
        declined=kept.declined,
        findings=kept.counted(),
        given=frozenset(kept.given),
        reviewers=reviewer_names(REVIEWERS),
        changed_acceptance_files=None if taken is None else taken.changed_files(),
    )


async def checked(
    context: RunContext,
    implementer_role: RoleDefinition[ImplementerResult],
    outcome: RoleOutcome[ImplementerResult],
    kept: Kept,
) -> RoleOutcome[ImplementerResult]:
    """Runs the check step on the implementer's committed result, and hands back the
    outcome whose result passes it. Meets FR-163 and FR-164.

    Raises CheckStepError when the result still fails after the last try.
    """
    copy = context.working_copy
    failures = await check_step(copy, context.taken, context.factory_plugin)
    for _ in range(CHECK_STEP_TRIES):
        if not failures:
            return outcome
        outcome = await context.runner.resume(
            outcome, implementer_role, retry_message(failures), copy.path
        )
        # A try that changes no file leaves the work the check step failed on.
        if await keep_result(copy, context.taken, outcome.result, kept) is not None:
            failures = await check_step(copy, context.taken, context.factory_plugin)
    if failures:
        raise CheckStepError(ending_reason(failures, CHECK_STEP_TRIES))
    return outcome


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
        await put_back(copy, taken)
    return await commit(copy, result.commit_message)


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
    return ReviewedWork(context.issue.body, () if taken is None else taken.tests.files)


async def review(
    context: RunContext, round_number: int, diff: ReviewDiff, kept: Kept
) -> list[NumberedFinding]:
    """Runs the round's review, with every reviewer, then the fact checker when a
    finding needs it, and keeps the round's findings with the fact checker's marks.
    Hands back the ones FR-113 counts as findings."""
    declined_ids = {declined.finding_id for declined in kept.declined}
    outcomes = EarlierOutcomes(kept.given, declined_ids, kept.dropped)
    work = reviewed_work(context)

    def message(reviewer: str) -> str:
        # Meets TR-21: only the reviewer's own findings from earlier rounds. The check
        # step passed on the work before the round started (FR-162, FR-164).
        own = [n for n in kept.findings if n.finding.reviewer == reviewer]
        return reviewer_message(work, own, outcomes, checks_passed=True)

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
            message,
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
    the round has any, and applies its result to the round's findings (FR-113).

    Only the round's own findings are checked, not one the fact checker left open in
    an earlier round. A fact it couldn't find out needs the owner, and a later round
    wouldn't change that.
    """
    given = findings_to_fact_check(findings)
    if not given:
        return FactChecked(findings, frozenset())
    result = await run_fact_checker(
        review_context, reviewed_work(context), given, context.issue_tool
    )
    # Meets FR-63.
    add_entry(context.review_list, check_entry(round_number, result, given))
    return apply_fact_check(findings, result)
