from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.github.api import GitHubError, GraphQL, Reply, Repo, ask
from software_factory.github.board import STATUS_AT, Moment, move_issue
from software_factory.github.changes import GitHubChange, make_change
from software_factory.github.finding_lists import indent
from software_factory.github.issue import Issue, post_comment
from software_factory.github.listed_calls import (
    DECISIONS,
    DISAGREEMENTS,
    MISSING_REASONS,
    PROTECTED_FILES,
    UNMET_CRITERIA,
    decision_lines,
    disagreement_lines,
    missing_reason_lines,
    protected_file_lines,
    unmet_criterion_lines,
)
from software_factory.github.merge_queue import join_merge_queue
from software_factory.github.owner_comments import left_for_owner, waits_on_owner
from software_factory.github.pull_request_comment import (
    fix_request_comment,
    review_comment,
)
from software_factory.github.pull_request_update import change_description
from software_factory.github.review_findings import to_check, where

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence

    from pydantic import JsonValue

    from software_factory.github.review_findings import (
        FixRequestFinding,
        NumberedFinding,
    )
    from software_factory.loop.protected_files import ChangedProtectedFile
    from software_factory.roles.agent_list import AgentListEntry
    from software_factory.roles.implementer import DeclinedFinding, ImplementerResult

# Words that say what a change on GitHub is, and what makes the change.
type Step = tuple[str, Callable[[], Awaitable[object]]]

READ_REPO = """
query ReadRepo($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) { id defaultBranchRef { name } }
}
"""

CREATE_PULL_REQUEST = """
mutation CreatePullRequest(
  $repositoryId: ID!, $base: String!, $head: String!, $title: String!, $body: String!
) {
  createPullRequest(input: {
    repositoryId: $repositoryId, baseRefName: $base, headRefName: $head,
    title: $title, body: $body
  }) {
    pullRequest { id number url }
  }
}
"""


@dataclass(frozen=True)
class RunRecord:
    """What a run keeps for its PR."""

    issue: Issue
    run_branch: str
    run_folder_name: str
    last_result: ImplementerResult
    declined: Sequence[DeclinedFinding]
    # From every round.
    findings: Sequence[NumberedFinding]
    given: frozenset[str]
    # Every reviewer that reviewed the work, named in a sentence, such as "the quality
    # reviewer and the doc reviewer".
    reviewers: str
    # The acceptance test files that FR-597-3 lists, or None when the run has no
    # acceptance test files.
    put_back_acceptance_files: Sequence[str] | None
    # Each time the run started or resumed a role.
    starts: Sequence[AgentListEntry]
    # Each protected file the run's work changes.
    protected_files: Sequence[ChangedProtectedFile]
    # Each fix request whose answer the fix validator's last check didn't accept, which
    # makes it a finding to check (FR-440-6, FR-744-3).
    fix_requests_to_check: Sequence[FixRequestFinding] = ()

    def has_finding_to_check(self) -> bool:
        return bool(to_check(self.findings) or self.fix_requests_to_check)

    def leaves_for_owner(self) -> bool:
        """Whether the last result lists a missing reason or an unmet criterion."""
        result = self.last_result
        return bool(result.missing_reasons or result.unmet_criteria)


@dataclass(frozen=True)
class PullRequestUpdate:
    """What a continuation puts on the run's PR."""

    record: RunRecord
    pull_request: PullRequest
    # With the fix validator's last verdict.
    fix_request: FixRequestFinding
    # The implementer's account of how it fixed the fix request's problems. Empty when
    # it gave none.
    how_fixed: str
    # None when the implementer declined no problem of the fix request.
    decline_reason: str | None
    # As `RunRecord.put_back_acceptance_files` and `RunRecord.starts`, for the
    # continuation alone.
    put_back_acceptance_files: Sequence[str] | None
    starts: Sequence[AgentListEntry]


class BranchRef(Reply):
    name: str


class Repository(Reply):
    id: str
    default_branch_ref: BranchRef


class ReadRepoReply(Reply):
    repository: Repository


class PullRequest(Reply):
    id: str
    number: int
    url: str

    @property
    def run_did(self) -> str:
        """What the run did with the PR, in words that follow "the run"."""
        return "opened its PR"


class UpdatedPullRequest(PullRequest):
    """The run's PR, once a continuation has put its work on it."""

    @property
    def run_did(self) -> str:
        return "brought its PR up to date"


class CreatedPullRequest(Reply):
    pull_request: PullRequest


class CreatePullRequestReply(Reply):
    create_pull_request: CreatedPullRequest


class OpenedPullRequestError(GitHubError):
    """The run's work is on its PR, and a request to GitHub after that failed.

    `changes` holds each change made on GitHub after the PR opened, or after the push
    of a continuation's work, the failed ones included.
    """

    def __init__(
        self,
        pull_request: PullRequest,
        error: GitHubError,
        changes: Sequence[GitHubChange],
    ) -> None:
        super().__init__(
            f"The run {pull_request.run_did}, {pull_request.url}, and then: {error}"
        )
        self.pull_request = pull_request
        self.changes = changes


@dataclass(frozen=True)
class OpenedPullRequest:
    pull_request: PullRequest
    # Each change made on GitHub after the PR opened, or after the push of a
    # continuation's work, with whether it got through.
    changes: Sequence[GitHubChange]


async def open_pull_request(
    graphql: GraphQL, repo: Repo, record: RunRecord, factory_version: str
) -> OpenedPullRequest:
    """Opens the run's PR, posts its comment on the PR, and moves the issue on the
    board. When the run has a finding to check, or the PR leaves something for the
    owner, it also posts a comment on the issue for each. When the PR is clean, it
    also has GitHub add it to the merge queue, where its base branch requires one.

    The run branch has to be pushed first.
    """
    variables: dict[str, JsonValue] = {"owner": repo.owner, "name": repo.name}
    repository = (await ask(graphql, READ_REPO, variables, ReadRepoReply)).repository
    variables = {
        "repositoryId": repository.id,
        "base": repository.default_branch_ref.name,
        "head": record.run_branch,
        "title": record.issue.title,
        "body": description(record, factory_version),
    }
    reply = await ask(graphql, CREATE_PULL_REQUEST, variables, CreatePullRequestReply)
    pull_request = reply.create_pull_request.pull_request
    comment: Step = (
        "Post the comment on the PR",
        lambda: post_comment(graphql, pull_request.id, review_comment(record)),
    )
    steps = [comment, *follow_ups(graphql, repo, record, pull_request)]
    return await take_steps(pull_request, steps)


async def update_pull_request(
    graphql: GraphQL, repo: Repo, update: PullRequestUpdate, factory_version: str
) -> OpenedPullRequest:
    """Brings the run's PR up to date with a continuation's work: changes its
    description, posts a new comment on it, and takes the same follow-ups as when the
    PR opens (FR-744-6).

    The run branch has to be pushed first.
    """
    record, before = update.record, update.pull_request
    pull_request = UpdatedPullRequest(
        id=before.id, number=before.number, url=before.url
    )
    steps: list[Step] = [
        # Meets FR-744-4.
        (
            "Bring the PR's description up to date",
            lambda: change_description(
                graphql, pull_request.id, description(record, factory_version)
            ),
        ),
        (
            "Post the comment on the PR that answers the fix request",
            lambda: post_comment(graphql, pull_request.id, fix_request_comment(update)),
        ),
        *follow_ups(graphql, repo, record, pull_request),
    ]
    return await take_steps(pull_request, steps)


def follow_ups(
    graphql: GraphQL, repo: Repo, record: RunRecord, pull_request: PullRequest
) -> list[Step]:
    """What the run does on the board, on the issue and in the merge queue once its
    work is on its PR."""
    moment = board_moment(record)
    status = factory_config().statuses[STATUS_AT[moment]]
    steps: list[Step] = [
        (
            f"Move the issue to {status.name} on the board",
            lambda: move_issue(graphql, record.issue, moment),
        ),
    ]
    if record.has_finding_to_check():
        # Meets FR-76.
        steps.append(
            (
                "Post the comment on the issue that says the PR waits on the owner",
                lambda: post_comment(
                    graphql, record.issue.id, waits_on_owner(record, pull_request)
                ),
            )
        )
    if record.leaves_for_owner():
        # Meets FR-590-5.
        steps.append(
            (
                "Post the comment on the issue that lists what's left for the owner",
                lambda: post_comment(
                    graphql, record.issue.id, left_for_owner(record, pull_request)
                ),
            )
        )
    if is_clean(record):
        # Meets FR-590-1.
        steps.append(
            (
                (
                    "Have GitHub add the PR to the merge queue where its base branch"
                    " requires the merge queue"
                ),
                lambda: join_merge_queue(
                    graphql, repo, pull_request.number, pull_request.id
                ),
            )
        )
    return steps


async def take_steps(
    pull_request: PullRequest, steps: Sequence[Step]
) -> OpenedPullRequest:
    """Raises OpenedPullRequestError when one of the steps fails."""
    # Each step runs even when another one fails, so one failed request doesn't lose
    # the others. Otherwise the board could show the issue as being worked on after
    # the run has ended.
    changes = [await make_change(change, step()) for change, step in steps]
    errors = [change.error for change in changes if change.error is not None]
    if errors:
        failed = GitHubError("\n\n".join(str(error) for error in errors))
        raise OpenedPullRequestError(pull_request, failed, changes) from errors[0]
    return OpenedPullRequest(pull_request, changes)


def is_clean(record: RunRecord) -> bool:
    """Whether none of FR-29, FR-597-2 and FR-120 applies to the run."""
    return not (
        record.has_finding_to_check()
        or record.put_back_acceptance_files
        or record.last_result.wrong_acceptance_tests
    )


def board_moment(record: RunRecord) -> Moment:
    """The moment the PR opens at, or is brought up to date at, which decides the
    issue's status on the board."""
    # Meets FR-29.
    if record.has_finding_to_check():
        return Moment.PR_OPENED_WITH_FINDING_TO_CHECK
    # Meets FR-597-2.
    if record.put_back_acceptance_files:
        return Moment.PR_OPENED_WITH_PUT_BACK_ACCEPTANCE_TEST
    # Meets FR-120.
    if record.last_result.wrong_acceptance_tests:
        return Moment.PR_OPENED_WITH_WRONG_ACCEPTANCE_TEST
    # Meets FR-603-3.
    if record.leaves_for_owner():
        return Moment.PR_OPENED_PART_OF_ISSUE
    # Meets FR-603-2.
    return Moment.PR_OPENED


def description(record: RunRecord, factory_version: str) -> str:
    """The PR's description. Leaves out each list that has nothing in it."""
    result = record.last_result
    # Meets FR-603-1 and TD-6.
    names_issue = "Part of" if record.leaves_for_owner() else "Closes"
    parts = [f"{names_issue} #{record.issue.number}", result.summary]
    sections = {
        "Declined findings": declined_lines(record),
        DISAGREEMENTS: disagreement_lines(result.disagreements),
        DECISIONS: decision_lines(result.decisions),
        PROTECTED_FILES: protected_file_lines(record.protected_files),
        MISSING_REASONS: missing_reason_lines(result),
        UNMET_CRITERIA: unmet_criterion_lines(result),
        # Meets FR-74.
        "Acceptance tests the implementer thinks are wrong": [
            f"- `{w.test}`, in `{w.file}`: {indent(w.reason)}"
            for w in result.wrong_acceptance_tests
        ],
    }
    parts.extend(
        f"## {heading}\n\n" + "\n".join(lines)
        for heading, lines in sections.items()
        if lines
    )
    # Meets FR-33.
    parts.append(f"Made by factory version `{factory_version}`.")
    # Meets FR-42.
    parts.append(transcripts_line(record.run_folder_name))
    return "\n\n".join(parts) + "\n"


def transcripts_line(run_folder_name: str) -> str:
    return f"The run's transcripts are in the run folder `{run_folder_name}`."


def declined_lines(record: RunRecord) -> list[str]:
    """Meets FR-18."""
    findings = {n.finding_id: n.finding for n in record.findings}
    lines = []
    for declined in record.declined:
        finding = findings.get(declined.finding_id)
        about = (
            "no review reported a finding with this ID."
            if finding is None
            else f"{where(finding)}: {indent(finding.problem)}"
        )
        lines.append(
            f"- **{declined.finding_id}**, {about}\n\n"
            f"  Declined because: {indent(declined.reason)}"
        )
    return lines
