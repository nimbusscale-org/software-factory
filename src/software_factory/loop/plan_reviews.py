"""The plan reviewer's and the doc reviewer's reviews in the planning loop, and the
findings the planner gets from them."""

import asyncio
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import review_copy
from software_factory.loop.findings import doc_reviewer_findings
from software_factory.loop.messages import ReviewedWork, TaskIssue, reviewer_message
from software_factory.loop.plan_answers import NotGivenFinding
from software_factory.loop.plan_messages import (
    doc_given,
    doc_numbered,
    first_review_message,
    plan_given,
    second_review_message,
)
from software_factory.loop.planning_copies import (
    doc_review_repo,
    staged_patch,
    with_planner_changes,
)
from software_factory.loop.planning_list import add_planning_entry
from software_factory.loop.reviewers import ReviewerStart, doc_review
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.plan_reviewer import PLAN_REVIEWER, plan_reviewer
from software_factory.roles.run import RoleFailedError

if TYPE_CHECKING:
    from collections.abc import Coroutine, Sequence
    from pathlib import Path

    from software_factory.git.command import CommitId
    from software_factory.github.review_findings import Mark, NumberedFinding
    from software_factory.loop.plan_messages import GivenFinding, PlanFinding
    from software_factory.loop.planning import PlanningContext
    from software_factory.loop.planning_copies import RoleCopy
    from software_factory.roles.definition import RoleDefinition
    from software_factory.roles.plan_reviewer import PlanReviewerResult
    from software_factory.roles.planner import PlannerResult
    from software_factory.roles.run import RoleOutcome


# The doc reviewer's marks that give the planner the review's findings (FR-406-11).
GIVING_DOC_MARKS: frozenset[Mark] = frozenset({"important", "to_check"})


@dataclass(frozen=True)
class ReviewFindings:
    """The findings of one review by the plan reviewer and the doc reviewer."""

    plan: list[PlanFinding]
    doc: list[NumberedFinding]

    def every(self) -> list[GivenFinding]:
        """Each finding, the plan reviewer's first."""
        return [*map(plan_given, self.plan), *map(doc_given, self.doc)]

    def given(self) -> list[GivenFinding]:
        """The findings the planner gets, or none (FR-406-11)."""
        if not self.plan and not any(
            n.finding.mark in GIVING_DOC_MARKS for n in self.doc
        ):
            return []
        return [n for n in self.every() if n.mark != "pre_existing"]

    def not_given(self) -> list[NotGivenFinding]:
        """The findings the planner doesn't get, when the review doesn't send the PR's
        changes to the owner (FR-406-34)."""
        given_ids = {n.finding_id for n in self.given()}
        return [
            NotGivenFinding(n.reviewer, n.text)
            for n in self.every()
            if n.finding_id not in given_ids
        ]


async def together[FirstT, SecondT](
    first: Coroutine[object, object, FirstT],
    second: Coroutine[object, object, SecondT],
) -> tuple[FirstT, SecondT]:
    """Runs `first` and `second` at the same time, and hands back what each hands
    back. When one raises, the other is cancelled, and the error of the one that
    raised is raised."""
    try:
        async with asyncio.TaskGroup() as group:
            first_task = group.create_task(first)
            second_task = group.create_task(second)
    except ExceptionGroup as group_error:
        # The first error alone, so the caller gets the coroutine's own error type,
        # not a group.
        error = group_error.exceptions[0]
    else:
        return first_task.result(), second_task.result()
    # Raised outside the except block, since a raise in it needs a `from`, which would
    # replace the error's own cause.
    raise error


@dataclass(frozen=True)
class PlannerChanges:
    """The PR's changes since its head branch branched off its base branch, with the
    planner's changes."""

    # As `git diff` prints them, with no binary file's contents.
    diff: str
    # As a patch that `git apply` takes.
    patch: bytes


@dataclass
class PlanReviewer:
    context: PlanningContext
    planner_copy: RoleCopy
    copy: RoleCopy
    # Where the PR's head branch branched off its base branch.
    start: CommitId
    outcome: RoleOutcome[PlanReviewerResult] | None = None

    async def planner_changes(self) -> PlannerChanges:
        """Writes the planner's changes into the plan reviewer's copy, and hands back
        the PR's changes with them."""
        diff = await with_planner_changes(self.planner_copy, self.copy, self.start)
        return PlannerChanges(diff, await staged_patch(self.copy, self.start))

    async def first_review(self, diff: str) -> PlanReviewerResult:
        context = self.context
        message = first_review_message(context.issue, context.blueprint, diff)
        self.outcome = await context.runner.start(
            self.role(), message, self.copy.path, self.copy.user
        )
        result = self.kept(self.outcome.result)
        if result.verdict is not None:
            message = f"The {PLAN_REVIEWER} gave a verdict in its first review."
            raise RoleFailedError(message)
        return result

    async def second_review(
        self, diff: str, given: Sequence[PlanFinding], answered: PlannerResult
    ) -> PlanReviewerResult:
        """Reviews the PR's changes after the planner's `answered` result, which
        answers the plan reviewer's findings of the first review, `given`."""
        if self.outcome is None:
            message = "The second review resumes the first one's session."
            raise ValueError(message)
        answers = {answer.finding_id: answer for answer in answered.answers}
        message = second_review_message(diff, given, answers)
        # Meets TD-406-4.
        self.outcome = await self.context.runner.resume(
            self.outcome, self.role(), message, self.copy.path
        )
        result = self.kept(self.outcome.result)
        # Meets FR-406-14.
        if result.verdict is None:
            message = f"The {PLAN_REVIEWER} gave no verdict in its second review."
            raise RoleFailedError(message)
        return result

    def kept(self, result: PlanReviewerResult) -> PlanReviewerResult:
        """Hands back `result` once the run folder keeps it (FR-406-27)."""
        add_planning_entry(self.context.planning_list, PLAN_REVIEWER, result)
        return result

    def role(self) -> RoleDefinition[PlanReviewerResult]:
        context = self.context
        return replace(
            plan_reviewer(context.issue_tool, context.pull_request_tool),
            turn_budget=context.settings.turn_budgets.plan_reviewer,
        )


@dataclass
class DocReviewer:
    """The doc reviewer's reviews in the planning loop. It keeps no session, so each
    review starts a new one (TR-406-4)."""

    context: PlanningContext
    # The bare clone of the remote.
    clone: Path
    # Where the PR's head branch branched off its base branch.
    start: CommitId
    # Each finding of its first review, which its second review gets (TR-406-3).
    first: list[NumberedFinding] = field(default_factory=list)

    async def review(self, review: int, patch: bytes) -> list[NumberedFinding]:
        """Each finding of the doc reviewer's `review`th review of the PR's changes,
        numbered. `patch` holds the PR's changes, with the planner's changes."""
        context = self.context
        issue = context.issue
        work = ReviewedWork(
            None if issue is None else TaskIssue(issue.body, issue.number)
        )
        message = reviewer_message(work, checks_passed=False, earlier=self.first)
        user = context.role_users.doc_reviewer
        async with (
            doc_review_repo(self.clone, self.start, patch) as (repo, diff),
            review_copy(repo, diff, user) as path,
        ):
            result = await doc_review(
                ReviewerStart(
                    context.runner,
                    message,
                    path,
                    user,
                    context.settings.turn_budgets,
                    # FR-167 holds for a run's issue, and FR-168 for the review
                    # command's.
                    has_parent_issue=False,
                )
            )
        # Meets FR-406-27.
        add_planning_entry(context.planning_list, DOC_REVIEWER, result)
        findings = doc_numbered(review, doc_reviewer_findings(result))
        if review == 1:
            self.first = findings
        return findings
