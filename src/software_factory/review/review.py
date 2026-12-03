"""The review command's review of one PR (FR-47)."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.git.command import GitError
from software_factory.git.pull_request_clone import pull_request_clone
from software_factory.github.api import GitHubError
from software_factory.github.issue import post_comment
from software_factory.github.pull_request import findings_comment, transcripts_line
from software_factory.loop.contract import ContractError
from software_factory.loop.messages import (
    ReviewedWork,
    findings_message,
    reviewer_message,
)
from software_factory.loop.reviewers import ReviewContext, reviewer_names, run_reviewers
from software_factory.loop.rounds import findings_to_give, keep_reviews
from software_factory.loop.settings import (
    SettingsError,
    project_settings,
    settings_file_at,
)
from software_factory.review.pull_request import read_pull_request
from software_factory.role_users import SFE_ROLE_USERS, RoleCommandError, RoleUsers
from software_factory.roles.run import RoleFailedError
from software_factory.roles.transcripts import TranscriptError

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from software_factory.git.pull_request_clone import PullRequestClone
    from software_factory.git.working_copy import Remote
    from software_factory.github.api import GraphQL, Repo
    from software_factory.github.review_findings import NumberedFinding
    from software_factory.review.pull_request import PullRequestToReview
    from software_factory.roles.run import RoleRunner

# Meets FR-64, FR-94 and FR-95.
REVIEW_ENDING_ERRORS = (
    GitHubError,
    GitError,
    ContractError,
    SettingsError,
    RoleFailedError,
    RoleCommandError,
    TranscriptError,
)

NOTHING_TO_FIX = (
    f"{reviewer_names().capitalize()} reported no important finding, so there's"
    " nothing to fix."
)


class ReviewEndedError(Exception):
    """The review command ended without a review. The message says why."""


@dataclass(frozen=True)
class ReviewRequest:
    repo: Repo
    pull_request_number: int


@dataclass(frozen=True)
class ReviewServices:
    graphql: GraphQL
    runner: RoleRunner
    remote: Callable[[Repo], Remote]
    factory_version: str
    run_folder_name: str
    # The run folder's list of reviews (FR-63), or None to keep no list.
    review_list: Path | None = None
    # The users the reviewers run as, the same as in a run (TD-32).
    role_users: RoleUsers = SFE_ROLE_USERS


@dataclass(frozen=True)
class Review:
    pull_request: PullRequestToReview
    # The findings FR-23 would give the implementer (FR-48).
    given: list[NumberedFinding]
    # The comment the review command posts on the PR (FR-49).
    comment: str
    # Why the comment couldn't be posted, or None when it was.
    comment_error: str | None = None

    def printed(self) -> str:
        """What the review command prints for the PR's author (FR-48)."""
        answer = findings_message(self.given) if self.given else f"{NOTHING_TO_FIX}\n"
        if self.comment_error is None:
            return (
                f"{answer}\nThe rest of the review is in a comment on the PR,"
                f" {self.pull_request.url}\n"
            )
        # Meets FR-96.
        return (
            f"{answer}\nThe rest of the review couldn't be posted on the PR:"
            f" {self.comment_error}\n\nHere it is instead:\n\n{self.comment}"
        )


async def review_pull_request(
    request: ReviewRequest, services: ReviewServices
) -> Review:
    """Reviews the PR and posts the review's comment on it.

    Raises ReviewEndedError when the review command ends without a review.
    """
    try:
        pull_request = await read_pull_request(
            services.graphql, request.repo, request.pull_request_number
        )
        async with pull_request_clone(
            services.remote(request.repo),
            pull_request.number,
            pull_request.base_ref_name,
        ) as clone:
            if clone.diff.start == clone.diff.end:
                message = (
                    "The PR has no changes since its head branched off its base"
                    " branch, such as a PR that's already merged. So there's nothing"
                    " to review."
                )
                raise ReviewEndedError(message)
            findings = await review_clone(clone, pull_request, services)
            head = clone.diff.end
    except REVIEW_ENDING_ERRORS as error:
        raise ReviewEndedError(str(error)) from error
    given = findings_to_give(findings)
    # Meets FR-90.
    comment = (
        f"The factory's reviewers, {reviewer_names()}, reviewed this PR at"
        f" `{head}`.\n\n"
        + findings_comment(
            findings,
            {n.finding_id for n in given},
            fact_dropped=(),
            author="the PR's author",
        )
        + f"\nReviewed by factory version `{services.factory_version}`."
        f" {transcripts_line(services.run_folder_name)}\n"
    )
    review = Review(pull_request=pull_request, given=given, comment=comment)
    try:
        # Meets FR-49.
        await post_comment(services.graphql, pull_request.id, comment)
    except GitHubError as error:
        return replace(review, comment_error=str(error))
    return review


async def review_clone(
    clone: PullRequestClone,
    pull_request: PullRequestToReview,
    services: ReviewServices,
) -> list[NumberedFinding]:
    """Reviews the PR's review diff with every reviewer, keeps each review in the
    review list, and hands back the reviews' findings.
    """
    # Meets FR-99.
    settings = project_settings(await settings_file_at(clone.path, clone.diff.start))
    # Meets TR-26: no earlier findings, as in a run's first round.
    message = reviewer_message(ReviewedWork(pull_request.issue_body()), [], (), ())
    review_context = ReviewContext(
        services.runner,
        clone.path,
        clone.diff,
        settings.turn_caps,
        services.role_users,
    )
    return await run_reviewers(
        review_context,
        lambda _: message,
        # The IDs of a run's first round, so the comment and the printed findings
        # name each finding the way a run's would (TD-12).
        lambda reviews: keep_reviews(
            services.review_list, round_number=1, reviews=reviews
        ),
    )
