from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.github.api import GitHubError, GraphQL, Reply, Repo, ask
from software_factory.github.board import STATUS_AT, Moment, move_issue
from software_factory.github.changes import GitHubChange, make_change
from software_factory.github.finding_lists import (
    NONE,
    findings_comment,
    indent,
    to_check_lines,
)
from software_factory.github.issue import Issue, post_comment
from software_factory.github.review_findings import to_check, where

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence

    from pydantic import JsonValue

    from software_factory.github.review_findings import FixVerdict, NumberedFinding
    from software_factory.roles.agent_list import AgentListEntry
    from software_factory.roles.implementer import DeclinedFinding, ImplementerResult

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

    def to_check(self) -> list[NumberedFinding]:
        return to_check(self.findings)

    def leaves_for_owner(self) -> bool:
        """Whether the last result lists a missing reason or an unmet criterion."""
        result = self.last_result
        return bool(result.missing_reasons or result.unmet_criteria)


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


class CreatedPullRequest(Reply):
    pull_request: PullRequest


class CreatePullRequestReply(Reply):
    create_pull_request: CreatedPullRequest


class OpenedPullRequestError(GitHubError):
    """The run's PR is open, and a request to GitHub after it failed.

    `changes` holds each change made on GitHub after the PR opened, the failed ones
    included.
    """

    def __init__(
        self,
        pull_request: PullRequest,
        error: GitHubError,
        changes: Sequence[GitHubChange],
    ) -> None:
        super().__init__(
            f"The run opened its PR, {pull_request.url}, and then: {error}"
        )
        self.pull_request = pull_request
        self.changes = changes


@dataclass(frozen=True)
class OpenedPullRequest:
    pull_request: PullRequest
    # Each change made on GitHub after the PR opened, each of which got through.
    changes: Sequence[GitHubChange]


async def open_pull_request(
    graphql: GraphQL, repo: Repo, record: RunRecord, factory_version: str
) -> OpenedPullRequest:
    """Opens the run's PR, posts its comment on the PR, and moves the issue on the
    board. When the run has a finding to check, or the PR leaves something for the
    owner, it also posts a comment on the issue for each.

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
    moment = board_moment(record)
    status = factory_config().statuses[STATUS_AT[moment]]
    steps: list[tuple[str, Callable[[], Awaitable[None]]]] = [
        (
            "Post the comment on the PR",
            lambda: post_comment(graphql, pull_request.id, review_comment(record)),
        ),
        (
            f"Move the issue to {status.name} on the board",
            lambda: move_issue(graphql, record.issue, moment),
        ),
    ]
    if record.to_check():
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
    # Each step runs even when another one fails, so one failed request doesn't lose
    # the others. Otherwise the board could show the issue as being worked on after
    # the run has ended.
    changes = [await make_change(change, step()) for change, step in steps]
    errors = [change.error for change in changes if change.error is not None]
    if errors:
        failed = GitHubError("\n\n".join(str(error) for error in errors))
        raise OpenedPullRequestError(pull_request, failed, changes) from errors[0]
    return OpenedPullRequest(pull_request, changes)


def board_moment(record: RunRecord) -> Moment:
    """The moment the PR opens at, which decides the issue's status on the board."""
    # Meets FR-29.
    if record.to_check():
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
        "Doc and code disagreements": [
            f"- **{d.item_id}**, in {indent(d.code)}: {indent(d.disagreement)}"
            for d in result.disagreements
        ],
        "Decisions on open points": [
            f"- On this text:\n\n{quote(d.text)}\n\n"
            f"  It left unclear: {indent(d.unclear)}\n\n"
            f"  The implementer chose: {indent(d.decision)}"
            for d in result.decisions
        ],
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


MISSING_REASONS = "Missing reasons"
UNMET_CRITERIA = "Acceptance criteria the implementer couldn't meet or show it met"


def missing_reason_lines(result: ImplementerResult) -> list[str]:
    """Meets FR-21."""
    return [
        f"- What's the reason for this decision?\n\n{quote(m.decision)}\n\n"
        f"  {indent(suggestion(m.suggested_reason))}"
        for m in result.missing_reasons
    ]


def unmet_criterion_lines(result: ImplementerResult) -> list[str]:
    """Meets FR-590-2."""
    return [
        f"- On this criterion:\n\n{quote(u.criterion)}\n\n  Why: {indent(u.reason)}"
        for u in result.unmet_criteria
    ]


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


def suggestion(suggested_reason: str | None) -> str:
    if suggested_reason is None:
        return "The implementer has no reason to suggest."
    return f"The implementer suggests: {suggested_reason}"


def review_comment(record: RunRecord) -> str:
    """The comment on the run's PR (FR-89). It opens with the reviewers (FR-90)."""
    return (
        f"The factory's reviewers, {record.reviewers}, reviewed the run's work in each"
        " round.\n\n"
        + findings_comment(record.findings, record.given)
        + fix_verdicts_comment(record.findings)
        + acceptance_comment(record)
        + turn_budget_comment(record.starts)
    )


def fix_verdicts_comment(findings: Sequence[NumberedFinding]) -> str:
    """Meets FR-448-1 and FR-62."""
    lines = [
        f"- **{n.finding_id}**, from the {n.finding.reviewer}, {where(n.finding)}:"
        f" {indent(n.finding.problem)}\n\n"
        f"  {verdict_text(n.finding.fix_verdict)}"
        for n in findings
        if n.finding.mark == "important" and n.finding.fix_verdict is not None
    ]
    heading = "The fix validator's verdicts"
    return f"\n## {heading}\n\n" + ("\n".join(lines) if lines else NONE) + "\n"


def verdict_text(verdict: FixVerdict) -> str:
    said = "Accepted" if verdict.accepted else "Not accepted"
    return f"{said}: {indent(verdict.reason)}"


def acceptance_comment(record: RunRecord) -> str:
    """Meets FR-597-3. Empty when the run has no acceptance test files."""
    if record.put_back_acceptance_files is None:
        return ""
    heading = (
        "Acceptance test files the implementer changed, which the workflow put back"
    )
    lines = [f"- `{file}`" for file in record.put_back_acceptance_files]
    return f"\n## {heading}\n\n" + ("\n".join(lines) if lines else NONE) + "\n"


def turn_budget_comment(starts: Sequence[AgentListEntry]) -> str:
    """Meets FR-528-3."""
    lines = [
        f"- The {start.agent}, {'resumed' if start.resumed else 'started'}:"
        f" {start.replies} turns, past its turn budget of {start.turn_budget}."
        for start in starts
        if start.past_turn_budget()
    ]
    heading = "Agents that took more turns than their turn budget"
    return f"\n## {heading}\n\n" + ("\n".join(lines) if lines else NONE) + "\n"


def waits_on_owner(record: RunRecord, pull_request: PullRequest) -> str:
    """The comment on the issue whose PR has a finding to check. Meets FR-76 and
    FR-121."""
    return (
        f"The factory's run on this issue opened its PR, {pull_request.url}. The PR"
        " waits on the owner because of these findings to check.\n\n"
        + "\n".join(to_check_lines(record.findings))
        + "\n"
    )


def left_for_owner(record: RunRecord, pull_request: PullRequest) -> str:
    """Meets FR-590-5."""
    sections = {
        MISSING_REASONS: missing_reason_lines(record.last_result),
        UNMET_CRITERIA: unmet_criterion_lines(record.last_result),
    }
    return (
        f"The factory's run on this issue opened its PR, {pull_request.url}. The PR"
        " is part of this issue, and leaves these for the owner.\n\n"
        + "\n\n".join(
            f"## {heading}\n\n" + "\n".join(lines)
            for heading, lines in sections.items()
            if lines
        )
        + "\n"
    )


def quote(text: str) -> str:
    """The text as a quote inside a list item, with every line quoted."""
    return "\n".join(f"  > {line}".rstrip() for line in text.splitlines())
