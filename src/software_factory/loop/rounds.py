from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import review_diff
from software_factory.git.working_copy import commit, head, reading_repo
from software_factory.github.pull_request import RunRecord
from software_factory.github.review_findings import NumberedFinding
from software_factory.loop.acceptance import (
    failing_on_work,
    passing_before_work,
    put_back,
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
    reviewer_message,
    round_message,
)
from software_factory.loop.review_list import add_entry, check_entry, review_entry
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
    from software_factory.github.pull_request import FailingFile
    from software_factory.github.review_findings import Mark
    from software_factory.loop.acceptance import TakenTests
    from software_factory.loop.reviewers import Review
    from software_factory.role_users import RoleUsers
    from software_factory.roles.implementer import DeclinedFinding, ImplementerResult
    from software_factory.roles.run import RoleRunner
    from software_factory.roles.workflow_tool import WorkflowTool


class NothingToReviewError(Exception):
    """The implementer's work changed no file."""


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
    # Given to the fact checker.
    issue_tool: WorkflowTool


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
    """Runs the acceptance test files. Then runs the implementer on the issue (FR-2),
    then the rounds.

    Commits each of the implementer's results (TD-8), and runs the acceptance test
    files on each commit.
    """
    taken = context.taken
    implementer_role = replace(
        implementer(() if taken is None else taken.tests.files),
        turn_cap=context.settings.turn_caps.implementer,
    )
    copy = context.working_copy
    passed_before = None
    if taken is not None:
        passed_before = await passing_before_work(copy, taken.tests)
    # The first review diff starts after the acceptance test files, since they
    # aren't the implementer's work (TR-3).
    work_start = await head(copy)
    diff_start = work_start
    outcome = await context.runner.start(
        implementer_role, context.issue.body, copy.path, copy.user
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
    failing_files = await failing_after_result(context)
    # Meets FR-8 and FR-10.
    for round_number in range(1, context.settings.rounds + 1):
        # Meets TD-28 and TD-63: a later round's copies show the run's earlier work.
        earlier_work_start = None if round_number == 1 else work_start
        diff = await review_diff(copy, diff_start, earlier_work_start)
        # Meets TR-4 in the rounds after this one.
        diff_start = diff.end
        findings = await review(context, round_number, diff, kept)
        given = findings_to_give(findings)
        # Meets FR-107.
        if not given and not failing_files:
            break
        kept.given.update(n.finding_id for n in given)
        # Meets TD-3 and FR-70.
        outcome = await context.runner.resume(
            outcome,
            implementer_role,
            round_message(given, failing_files),
            copy.path,
        )
        # Meets TR-5. The acceptance test files aren't run again, since the work
        # they ran on is the same.
        if await keep_result(copy, taken, outcome.result, kept) is None:
            break
        failing_files = await failing_after_result(context)
    return RunRecord(
        issue=context.issue,
        run_branch=copy.run_branch,
        run_folder_name=context.run_folder_name,
        last_result=outcome.result,
        declined=kept.declined,
        findings=kept.counted(),
        given=frozenset(kept.given),
        reviewers=reviewer_names(),
        passed_before=passed_before,
        changed_acceptance_files=None if taken is None else taken.changed_files(),
        failing=None if taken is None else failing_files,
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
        await put_back(copy, taken)
    return await commit(copy, result.commit_message)


async def failing_after_result(context: RunContext) -> list[FailingFile]:
    """Each acceptance test file that fails on the implementer's committed result."""
    if context.taken is None:
        return []
    return await failing_on_work(context.working_copy, context.taken.tests)


GIVEN_MARKS: frozenset[Mark] = frozenset({"important", "nit"})


def findings_to_give(findings: Sequence[NumberedFinding]) -> list[NumberedFinding]:
    """The findings the implementer gets from a round, or none (FR-23, FR-106)."""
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
        # Meets TR-21: only the reviewer's own findings from earlier rounds.
        own = [n for n in kept.findings if n.finding.reviewer == reviewer]
        return reviewer_message(work, own, outcomes)

    async with reading_repo(context.working_copy) as repo:
        review_context = ReviewContext(
            context.runner,
            repo,
            diff,
            context.settings.turn_caps,
            context.role_users,
        )
        findings = await run_reviewers(
            review_context,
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
