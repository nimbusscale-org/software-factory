"""The reviewers that review the work, and how the workflow runs them together."""

import asyncio
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.git.review_copy import left_review_copy, review_copy
from software_factory.loop.contract import TargetFolder, make
from software_factory.loop.findings import (
    doc_reviewer_findings,
    quality_reviewer_findings,
)
from software_factory.loop.job_list import from_json
from software_factory.loop.progress import counted, role_job
from software_factory.roles.doc_reviewer import (
    DOC_REVIEWER,
    DocReviewerResult,
    doc_reviewer,
)
from software_factory.roles.quality_reviewer import (
    QUALITY_REVIEWER,
    UNCOMMITTED_CHANGES,
    QualityReviewerResult,
    quality_reviewer,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping, Sequence
    from contextlib import AbstractAsyncContextManager
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.config import TurnBudgets
    from software_factory.git.review_copy import ReviewDiff
    from software_factory.github.review_findings import ReviewerFinding
    from software_factory.loop.progress import Progress
    from software_factory.role_users import RoleUser, RoleUsers
    from software_factory.roles.definition import ResultModel, RoleDefinition
    from software_factory.roles.run import RoleOutcome, RoleRunner


@dataclass(frozen=True)
class Review:
    """One reviewer's review of a review diff."""

    reviewer: str
    # What the reviewer handed back.
    result: ResultModel
    findings: list[ReviewerFinding]

    def how_it_ended(self) -> str:
        """How the reviewer's job ended, as the progress comment says it."""
        return f"{counted(len(self.findings), 'finding')}."


@dataclass(frozen=True)
class ResumedJobs:
    """What a resumed run's job list holds for the jobs of a `ReviewContext`, by each
    role's name."""

    # Each review whose finish the job list holds (TD-381-6).
    finished: Mapping[str, Review] = field(default_factory=dict)
    # The session that each role's job with no finish carries on (TD-381-3), in the
    # copy its stopped run left.
    sessions: Mapping[str, str] = field(default_factory=dict)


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
    # The run's folder that holds each role's copy for the job, at its user's name, or
    # None for a temporary folder for each.
    copies: Path | None = None
    # What a resumed run's job list holds for the jobs.
    resumed: ResumedJobs = field(default_factory=ResumedJobs)
    # Lists each job as it starts and ends, or None to list none.
    progress: Progress | None = None


def job_copy(
    review_context: ReviewContext, user: RoleUser, session: str | None
) -> AbstractAsyncContextManager[Path]:
    """The copy that a role's job runs in: the one the job's stopped run left, when the
    job carries on `session` in a resumed run, or else a new review copy of the review
    diff."""
    if session is not None and review_context.copies is not None:
        return left_review_copy(review_context.copies, user)
    return review_copy(
        review_context.repo, review_context.diff, user, review_context.copies
    )


@dataclass(frozen=True)
class ReviewerStart:
    runner: RoleRunner
    message: str
    # The review copy the reviewer runs in.
    path: Path
    user: RoleUser
    turn_budgets: TurnBudgets
    has_parent_issue: bool
    # The session the reviewer carries on in a resumed run (TD-381-3), or None to start
    # it in a new session.
    session: str | None = None

    async def run[ResultT: ResultModel](
        self, definition: RoleDefinition[ResultT]
    ) -> RoleOutcome[ResultT]:
        if self.session is None:
            return await self.runner.start(
                definition, self.message, self.path, self.user
            )
        return await self.runner.carry_on(
            definition, self.message, self.path, self.user, self.session
        )


@dataclass(frozen=True)
class Reviewer:
    name: str
    # Runs the reviewer in its review copy.
    review: Callable[[ReviewerStart], Awaitable[Review]]
    # The reviewer's user, of the role users.
    user: Callable[[RoleUsers], RoleUser]
    # Makes the reviewer's review from its result, as its finish in a job list holds
    # it.
    recorded: Callable[[JsonValue], Review]


async def quality_review(start: ReviewerStart) -> Review:
    # Meets TR-526-1, and FR-645-1 through the error it raises when it fails.
    await make("setup", TargetFolder(start.path, "the review copy", start.user))
    definition = replace(
        quality_reviewer(UNCOMMITTED_CHANGES),
        turn_budget=start.turn_budgets.quality_reviewer,
    )
    return quality_review_of((await start.run(definition)).result)


def quality_review_of(result: QualityReviewerResult) -> Review:
    return Review(QUALITY_REVIEWER, result, quality_reviewer_findings(result))


async def doc_review(start: ReviewerStart) -> Review:
    # No project setup in its review copy, since it runs none of the project's code.
    definition = replace(
        doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=start.has_parent_issue),
        turn_budget=start.turn_budgets.doc_reviewer,
    )
    return doc_review_of((await start.run(definition)).result)


def doc_review_of(result: DocReviewerResult) -> Review:
    return Review(DOC_REVIEWER, result, doc_reviewer_findings(result))


# Meets FR-600-1 and FR-600-2. This order is the order of a round's finding IDs.
REVIEWERS = (
    Reviewer(
        QUALITY_REVIEWER,
        quality_review,
        lambda users: users.quality_reviewer,
        lambda result: quality_review_of(from_json(QualityReviewerResult, result)),
    ),
    Reviewer(
        DOC_REVIEWER,
        doc_review,
        lambda users: users.doc_reviewer,
        lambda result: doc_review_of(from_json(DocReviewerResult, result)),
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
    `keep` hands back. A review whose finish a resumed run's job list holds counts as
    ended, and its reviewer doesn't run.
    """
    finished = review_context.resumed.finished
    ended: dict[str, Review] = dict(finished)
    to_run = [reviewer for reviewer in reviewers if reviewer.name not in finished]
    # The reviewers run at the same time (TD-22). When one reviewer's job aborts, which
    # ends the run or the review command's review (FR-80, FR-95), the task group stops
    # the other reviewers, since their work can't be used.
    try:
        async with asyncio.TaskGroup() as group:
            for reviewer in to_run:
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
    # finding IDs (TD-601-1) don't depend on which reviewer finished first.
    return [ended[r.name] for r in reviewers if r.name in ended]


async def review_in_copy(
    review_context: ReviewContext,
    reviewer: Reviewer,
    message: Callable[[str], str],
    ended: dict[str, Review],
) -> None:
    """Runs the reviewer, and adds its review to `ended` by the reviewer's name."""
    user = reviewer.user(review_context.role_users)
    session = review_context.resumed.sessions.get(reviewer.name)
    with role_job(review_context.progress, reviewer.name) as end:
        async with job_copy(review_context, user, session) as path:
            review = await reviewer.review(
                ReviewerStart(
                    review_context.runner,
                    message(reviewer.name),
                    path,
                    user,
                    review_context.turn_budgets,
                    review_context.has_parent_issue,
                    session,
                )
            )
            # Added before the review copy is removed, since the task group can stop
            # the task while it's being removed.
            ended[reviewer.name] = review
            end(review.how_it_ended())
