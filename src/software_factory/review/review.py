"""The review command's review of one PR (FR-600-2, FR-590-6, FR-170)."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.git.command import GitError
from software_factory.git.pull_request_clone import pull_request_clone
from software_factory.github.api import GitHubError
from software_factory.github.finding_lists import findings_comment
from software_factory.github.issue import post_comment
from software_factory.github.pull_request import transcripts_line
from software_factory.loop.contract import ContractError
from software_factory.loop.decision_review import decision_reviewer_with
from software_factory.loop.fact_check import (
    apply_fact_check,
    findings_to_fact_check,
    run_fact_checker,
)
from software_factory.loop.messages import (
    FINDINGS_INTRO,
    ReviewedWork,
    TaskIssue,
    block_quote,
    decision_reviewer_message,
    finding_text,
    findings_message,
    reviewer_message,
)
from software_factory.loop.review_list import add_entry, check_entry
from software_factory.loop.reviewers import (
    REVIEWERS,
    ReviewContext,
    reviewer_names,
    run_reviewers,
)
from software_factory.loop.rounds import findings_to_give, keep_reviews
from software_factory.loop.settings import (
    SettingsError,
    project_settings,
    settings_file_at,
)
from software_factory.review.pull_request import read_pull_request
from software_factory.role_users import SFE_ROLE_USERS, RoleCommandError, RoleUsers
from software_factory.roles.decision_reviewer import DECISION_REVIEWER
from software_factory.roles.issue_tool import github_issue_tool
from software_factory.roles.role_result import RoleFailedError
from software_factory.roles.transcripts import TranscriptError

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from software_factory.git.pull_request_clone import PullRequestClone
    from software_factory.git.working_copy import Remote
    from software_factory.github.api import GraphQL, Repo
    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.reviewers import Reviewer
    from software_factory.review.pull_request import PullRequestToReview
    from software_factory.roles.fact_checker import OpenFinding
    from software_factory.roles.run import RoleRunner
    from software_factory.roles.workflow_tool import WorkflowTool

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


def nothing_to_fix(reviewers: Sequence[Reviewer]) -> str:
    if len(reviewers) > 1:
        return (
            f"{reviewer_names(reviewers).capitalize()} reported no important finding,"
            " so there's nothing to fix."
        )
    # Meets FR-377-1.
    return (
        f"Only the {reviewers[0].name} reviewed your change, and it reported no"
        " important finding, so there's nothing to fix."
    )


class ReviewEndedError(Exception):
    """The review command ended without a review. The message says why."""


# The name of each reviewer the review command can run (FR-170).
REVIEWER_NAMES = (*(r.name for r in REVIEWERS), DECISION_REVIEWER)


@dataclass(frozen=True)
class ReviewRequest:
    repo: Repo
    pull_request_number: int
    # The one reviewer to run, by its name in REVIEWER_NAMES (FR-170), or None to run
    # each one in REVIEWERS (FR-600-2), and the decision reviewer when the PR's
    # description lists a decision (FR-590-6).
    reviewer: str | None = None

    def __post_init__(self) -> None:
        if self.reviewer is not None and self.reviewer not in REVIEWER_NAMES:
            message = f"No reviewer is named {self.reviewer!r}."
            raise ValueError(message)

    def reviewers(
        self, pull_request: PullRequestToReview, issue_tool: WorkflowTool
    ) -> tuple[Reviewer, ...]:
        """The reviewers to run on the PR, with the decision reviewer reading the
        project's issues through `issue_tool`."""
        decision = decision_reviewer_with(issue_tool)
        if self.reviewer is None:
            if pull_request.lists_decision():
                return (*REVIEWERS, decision)
            return REVIEWERS
        return tuple(r for r in (*REVIEWERS, decision) if r.name == self.reviewer)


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


STILL_OPEN_INTRO = (
    "The fact checker checked the reviews' findings to check, and couldn't settle"
    " these. Each one says what the fact checker tried, and what to check."
)


@dataclass(frozen=True)
class OpenToCheck:
    """A finding to check that the fact checker left open (FR-112)."""

    numbered: NumberedFinding
    check: OpenFinding


@dataclass(frozen=True)
class ReviewedFindings:
    """The findings of the review command's reviews, once the fact checker checked
    them."""

    # The reviewers that reviewed the PR.
    reviewers: tuple[Reviewer, ...]
    checked: list[NumberedFinding]
    still_open: list[OpenToCheck]


@dataclass(frozen=True)
class Review:
    pull_request: PullRequestToReview
    reviewers: tuple[Reviewer, ...]
    # The findings FR-23 would give the implementer (FR-48).
    given: list[NumberedFinding]
    # Meets FR-117.
    still_open: list[OpenToCheck]
    # The comment the review command posts on the PR (FR-49).
    comment: str
    # Why the comment couldn't be posted, or None when it was.
    comment_error: str | None = None

    def printed(self) -> str:
        """What the review command prints for the PR's author (FR-48, FR-117)."""
        answer = (
            findings_message(self.given, findings_intro(self.reviewers))
            if self.given
            else f"{nothing_to_fix(self.reviewers)}\n"
        )
        if self.still_open:
            answer += f"\n{still_open_message(self.still_open)}"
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


def findings_intro(reviewers: Sequence[Reviewer]) -> str:
    if len(reviewers) > 1:
        return FINDINGS_INTRO
    # Meets FR-377-1.
    return (
        f"Only the {reviewers[0].name} reviewed your change. Here are its findings."
        " Fix each one, or decline it with a reason."
    )


def still_open_message(still_open: Sequence[OpenToCheck]) -> str:
    """Meets FR-117."""
    parts = [STILL_OPEN_INTRO]
    parts.extend(
        finding_text(o.numbered)
        # Quoted, since the fact checker's text can hold headings of its own.
        + f"\n\n**What the fact checker tried:**\n\n{block_quote(o.check.tried)}"
        + f"\n\n**Why it's open:**\n\n{block_quote(o.check.why_open)}"
        + "\n\n**What the fact checker says to check:**"
        f"\n\n{block_quote(o.check.what_to_check)}"
        for o in still_open
    )
    return "\n\n".join(parts) + "\n"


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
            reviewed = await review_clone(clone, pull_request, request, services)
            head = clone.diff.end
    except REVIEW_ENDING_ERRORS as error:
        raise ReviewEndedError(str(error)) from error
    reviewers = reviewed.reviewers
    checked = reviewed.checked
    given = findings_to_give(checked)
    # Meets FR-90.
    comment = (
        f"{reviewed_by(reviewers)} reviewed this PR at `{head}`.\n\n"
        + findings_comment(
            checked,
            {n.finding_id for n in given},
            author="the PR's author",
        )
        + f"\nReviewed by factory version `{services.factory_version}`."
        f" {transcripts_line(services.run_folder_name)}\n"
    )
    review = Review(
        pull_request=pull_request,
        reviewers=reviewers,
        given=given,
        still_open=reviewed.still_open,
        comment=comment,
    )
    try:
        # Meets FR-49.
        await post_comment(services.graphql, pull_request.id, comment)
    except GitHubError as error:
        return replace(review, comment_error=str(error))
    return review


def reviewed_by(reviewers: Sequence[Reviewer]) -> str:
    """The subject of the comment's opening sentence, which names each reviewer
    that ran."""
    if len(reviewers) == 1:
        # Meets FR-377-1.
        return f"Only the factory's {reviewers[0].name}"
    return f"The factory's reviewers, {reviewer_names(reviewers)},"


async def review_clone(
    clone: PullRequestClone,
    pull_request: PullRequestToReview,
    request: ReviewRequest,
    services: ReviewServices,
) -> ReviewedFindings:
    """Reviews the PR's review diff with the request's reviewers, has the fact
    checker check the reviews' findings to check (FR-116), keeps each review and check
    in the review list, and hands back the findings.
    """
    issue_tool = github_issue_tool(services.graphql, request.repo)
    reviewers = request.reviewers(pull_request, issue_tool)
    # Meets FR-99.
    settings = project_settings(await settings_file_at(clone.path, clone.diff.start))
    closing = pull_request.closing_issue()
    work = ReviewedWork(
        None if closing is None else TaskIssue(closing.body, closing.number)
    )
    # Meets TR-26: no check step passed, since the review command runs none.
    message = reviewer_message(work, checks_passed=False)
    # Meets TR-590-2.
    decisions_message = decision_reviewer_message(
        work, pull_request.listed_decisions(), checks_passed=False
    )
    review_context = ReviewContext(
        services.runner,
        clone.path,
        clone.diff,
        settings.turn_budgets,
        services.role_users,
        has_parent_issue=pull_request.closes_sub_issue(),
    )
    findings = await run_reviewers(
        review_context,
        reviewers,
        lambda name: decisions_message if name == DECISION_REVIEWER else message,
        # The IDs of a run's first round, so the comment and the printed findings
        # name each finding the way a run's would (TD-601-1).
        lambda reviews: keep_reviews(
            services.review_list, round_number=1, reviews=reviews
        ),
    )
    to_fact_check = findings_to_fact_check(findings)
    if not to_fact_check:
        return ReviewedFindings(reviewers, findings, [])
    result = await run_fact_checker(review_context, work, to_fact_check, issue_tool)
    # Meets FR-63.
    add_entry(services.review_list, check_entry(1, result, to_fact_check))
    open_checks = {o.finding_id: o for o in result.still_open}
    return ReviewedFindings(
        reviewers,
        apply_fact_check(findings, result).counted(),
        [
            OpenToCheck(n, open_checks[n.finding_id])
            for n in to_fact_check
            if n.finding_id in open_checks
        ],
    )
