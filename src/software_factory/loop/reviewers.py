"""The reviewers that review the work, and how the workflow runs them together."""

import asyncio
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import review_copy
from software_factory.loop.contract import TargetFolder, make
from software_factory.loop.findings import (
    doc_reviewer_findings,
    quality_reviewer_findings,
)
from software_factory.loop.job_list import JobList
from software_factory.roles.doc_reviewer import DOC_REVIEWER, doc_reviewer
from software_factory.roles.quality_reviewer import (
    QUALITY_REVIEWER,
    UNCOMMITTED_CHANGES,
    quality_reviewer,
)
from software_factory.roles.run import NewSession

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence
    from pathlib import Path

    from software_factory.config import TurnBudgets
    from software_factory.git.review_copy import ReviewDiff
    from software_factory.github.review_findings import ReviewerFinding
    from software_factory.loop.job_list import JobKind
    from software_factory.role_users import RoleUser, RoleUsers
    from software_factory.roles.definition import ResultModel
    from software_factory.roles.run import RoleRunner


@dataclass(frozen=True)
class Review:
    """One reviewer's review of a review diff."""

    reviewer: str
    # What the reviewer handed back.
    result: ResultModel
    findings: list[ReviewerFinding]


@dataclass(frozen=True)
class ReviewContext:
    runner: RoleRunner
    # A repo of the workflow's own that holds both of the diff's commits.
    repo: Path
    diff: ReviewDiff
    turn_budgets: TurnBudgets
    role_users: RoleUsers
    # Whether the doc reviewer's prompt gets FR-167's rule (TD-69): the run's issue has
    # a parent issue, or in the review command, the PR closes exactly one issue and it
    # has a parent issue (FR-168).
    has_parent_issue: bool
    # The run's job list (TD-381-4), where each reviewer's or checker's new session is
    # recorded. The default keeps no list.
    job_list: JobList = field(default_factory=lambda: JobList(None))


@dataclass(frozen=True)
class ReviewerStart:
    runner: RoleRunner
    message: str
    # The review copy the reviewer runs in.
    path: Path
    user: RoleUser
    turn_budgets: TurnBudgets
    has_parent_issue: bool
    # The ID the reviewer's new session gets, or None to have Claude Code pick one.
    session_id: str | None = None


@dataclass(frozen=True)
class Reviewer:
    name: str
    # The kind of the reviewer's jobs in the job list.
    kind: JobKind
    # Runs the reviewer in its review copy.
    review: Callable[[ReviewerStart], Awaitable[Review]]
    # The reviewer's user, of the role users.
    user: Callable[[RoleUsers], RoleUser]


async def quality_review(start: ReviewerStart) -> Review:
    # Meets TR-23, and TR-34 through the error it raises when it fails.
    await make("setup", TargetFolder(start.path, "the review copy", start.user))
    definition = replace(
        quality_reviewer(UNCOMMITTED_CHANGES),
        turn_budget=start.turn_budgets.quality_reviewer,
    )
    outcome = await start.runner.start_session(
        definition, start.message, NewSession(start.path, start.user, start.session_id)
    )
    return Review(
        QUALITY_REVIEWER, outcome.result, quality_reviewer_findings(outcome.result)
    )


async def doc_review(start: ReviewerStart) -> Review:
    # No project setup in its review copy, since it runs none of the project's code.
    definition = replace(
        doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=start.has_parent_issue),
        turn_budget=start.turn_budgets.doc_reviewer,
    )
    outcome = await start.runner.start_session(
        definition, start.message, NewSession(start.path, start.user, start.session_id)
    )
    return Review(DOC_REVIEWER, outcome.result, doc_reviewer_findings(outcome.result))


# Meets FR-61 and FR-47. This order is the order of a round's finding IDs.
REVIEWERS = (
    Reviewer(
        QUALITY_REVIEWER,
        "quality_reviewer",
        quality_review,
        lambda users: users.quality_reviewer,
    ),
    Reviewer(
        DOC_REVIEWER, "doc_reviewer", doc_review, lambda users: users.doc_reviewer
    ),
)


def reviewer_names(reviewers: Sequence[Reviewer]) -> str:
    """The reviewers' names, joined into one phrase for a sentence."""
    names = [f"the {reviewer.name}" for reviewer in reviewers]
    if len(names) == 1:
        return names[0]
    return f"{', '.join(names[:-1])} and {names[-1]}"


async def run_reviewers[KeptT](
    review_context: ReviewContext,
    reviewers: Sequence[Reviewer],
    message: Callable[[str], str],
    keep: Callable[[list[Review]], KeptT],
) -> KeptT:
    """Runs the reviewers on the review diff, each in a review copy of its own (TD-23).

    `message` gives the message that starts the reviewer it's given the name of. Hands
    each review that ended to `keep`, in the order of `reviewers`, and hands back what
    `keep` hands back.
    """
    ended: dict[str, Review] = {}
    # The reviewers run at the same time (TD-22). When one reviewer's job aborts, which
    # ends the run or the review command's review (FR-80, FR-95), the task group stops
    # the other reviewers, since their work can't be used.
    try:
        async with asyncio.TaskGroup() as group:
            for reviewer in reviewers:
                group.create_task(
                    review_in_copy(review_context, reviewer, message, ended)
                )
    except ExceptionGroup as group_error:
        # When two reviewers end it together, the first one's reason is enough to end
        # it.
        error = group_error.exceptions[0]
    else:
        return keep(in_order(reviewers, ended))
    # A review that ended before another reviewer's job aborted is kept too, so the
    # run folder still holds it (FR-63).
    keep(in_order(reviewers, ended))
    # Raised outside the except block, since a raise in it needs a `from`, which would
    # replace the error's own cause.
    raise error


def in_order(reviewers: Sequence[Reviewer], ended: dict[str, Review]) -> list[Review]:
    # In the order of `reviewers`, not the order the reviewers end in, so a round's
    # finding IDs (TD-12) don't depend on which reviewer finished first.
    return [ended[r.name] for r in reviewers if r.name in ended]


async def review_in_copy(
    review_context: ReviewContext,
    reviewer: Reviewer,
    message: Callable[[str], str],
    ended: dict[str, Review],
) -> None:
    """Runs the reviewer, and adds its review to `ended` by the reviewer's name."""
    user = reviewer.user(review_context.role_users)
    async with review_copy(review_context.repo, review_context.diff, user) as path:
        session_id = review_context.job_list.start(reviewer.kind, path)
        # Added before the review copy is removed, since the task group can stop the
        # task while it's being removed.
        ended[reviewer.name] = await reviewer.review(
            ReviewerStart(
                review_context.runner,
                message(reviewer.name),
                path,
                user,
                review_context.turn_budgets,
                review_context.has_parent_issue,
                session_id,
            )
        )
