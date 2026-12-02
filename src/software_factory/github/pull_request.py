from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.github.api import GitHubError, GraphQL, Reply, Repo, ask
from software_factory.github.board import Moment, move_issue
from software_factory.github.issue import Issue, post_comment
from software_factory.github.review_findings import (
    MARK_NAMES,
    not_given,
    to_check,
    where,
    with_article,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Collection, Sequence

    from pydantic import JsonValue

    from software_factory.github.review_findings import (
        NumberedFinding,
        ReviewerFinding,
    )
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

NONE = "None."


@dataclass(frozen=True)
class FailingFile:
    """An acceptance test file whose tests fail."""

    file: str
    # Sentences on how the file's run ended, such as its exit code, then the end of
    # its output.
    how_it_failed: str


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
    # Each finding to check the fact checker made a dropped candidate, from every
    # round. None of them is in `findings`, since each counts as its review's dropped
    # candidate (FR-113).
    fact_dropped: Sequence[NumberedFinding]
    given: frozenset[str]
    # Every reviewer that reviewed the work, named in a sentence, such as "the quality
    # reviewer and the doc reviewer".
    reviewers: str
    # The acceptance test files that FR-72 lists, or None when the run has no
    # acceptance test files.
    passed_before: Sequence[str] | None
    # The acceptance test files that FR-73 lists, or None when the run has no
    # acceptance test files.
    changed_acceptance_files: Sequence[str] | None
    # The acceptance test files that FR-75 lists, or None when the run has no
    # acceptance test files.
    failing: Sequence[FailingFile] | None

    def to_check(self) -> list[NumberedFinding]:
        return to_check(self.findings)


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

    So the run still ends, but it isn't a run that ended without a PR.
    """

    def __init__(self, pull_request: PullRequest, error: GitHubError) -> None:
        super().__init__(
            f"The run opened its PR, {pull_request.url}, and then: {error}"
        )
        self.pull_request = pull_request


async def open_pull_request(
    graphql: GraphQL, repo: Repo, record: RunRecord, factory_version: str
) -> PullRequest:
    """Opens the run's PR, posts its comment on the PR, and moves the issue on the
    board. When a review reported a finding to check, it also posts a comment on the
    issue.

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
    try:
        await post_comment(graphql, pull_request.id, review_comment(record))
    except GitHubError as error:
        raise OpenedPullRequestError(pull_request, error) from error
    steps: list[Callable[[], Awaitable[None]]] = [
        lambda: move_issue(graphql, record.issue, moment)
    ]
    if record.to_check():
        # Meets FR-76.
        steps.append(
            lambda: post_comment(
                graphql, record.issue.id, waits_on_owner(record, pull_request)
            )
        )
    # The move runs even when the comment on the issue fails, and the comment runs
    # even when the move fails, so one failed request doesn't lose the other.
    errors: list[GitHubError] = []
    for step in steps:
        try:
            await step()
        except GitHubError as error:
            errors.append(error)
    if errors:
        failed = GitHubError("\n\n".join(str(error) for error in errors))
        raise OpenedPullRequestError(pull_request, failed) from errors[0]
    return pull_request


def board_moment(record: RunRecord) -> Moment:
    """The moment the PR opens at, which decides the issue's status on the board."""
    # Meets FR-29.
    if record.to_check():
        return Moment.PR_OPENED_WITH_FINDING_TO_CHECK
    # Meets FR-105.
    if record.failing:
        return Moment.PR_OPENED_WITH_FAILING_ACCEPTANCE_TEST
    # Meets FR-104.
    return Moment.PR_OPENED


def description(record: RunRecord, factory_version: str) -> str:
    """The PR's description. Leaves out each list that has nothing in it."""
    result = record.last_result
    # Meets FR-16 and TD-6.
    parts = [f"Closes #{record.issue.number}", result.summary]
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
        "Missing reasons": [
            f"- What's the reason for this decision?\n\n{quote(m.decision)}\n\n"
            f"  {indent(suggestion(m.suggested_reason))}"
            for m in result.missing_reasons
        ],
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


def suggestion(suggested_reason: str | None) -> str:
    if suggested_reason is None:
        return "The implementer has no reason to suggest."
    return f"The implementer suggests: {suggested_reason}"


def review_comment(record: RunRecord) -> str:
    """The comment on the run's PR (FR-89). It opens with the reviewers (FR-90)."""
    return (
        f"The factory's reviewers, {record.reviewers}, reviewed the run's work in each"
        " round.\n\n"
        + findings_comment(record.findings, record.given, record.fact_dropped)
        + acceptance_comment(record)
    )


def acceptance_comment(record: RunRecord) -> str:
    """Meets FR-72, FR-73 and FR-75. Empty when the run has no acceptance test files."""
    sections: dict[str, list[str]] = {}
    if record.passed_before is not None:
        heading = "Acceptance test files that passed before the implementer started"
        sections[heading] = [f"- `{file}`" for file in record.passed_before]
    if record.changed_acceptance_files is not None:
        heading = (
            "Acceptance test files the implementer changed, which the workflow put back"
        )
        sections[heading] = [f"- `{file}`" for file in record.changed_acceptance_files]
    if record.failing is not None:
        sections["Acceptance test files that fail"] = [
            f"- `{failing.file}`: {indent(failing.how_it_failed)}"
            for failing in record.failing
        ]
    return "".join(
        f"\n## {heading}\n\n" + ("\n".join(lines) if lines else NONE) + "\n"
        for heading, lines in sections.items()
    )


def waits_on_owner(record: RunRecord, pull_request: PullRequest) -> str:
    """The comment on the issue whose PR has a finding to check."""
    return (
        f"The factory's run on this issue opened its PR, {pull_request.url}. The PR"
        " waits on the owner because of these findings to check.\n\n"
        + "\n".join(to_check_lines(record.findings))
        + "\n"
    )


def findings_comment(
    findings: Sequence[NumberedFinding],
    given: Collection[str],
    fact_dropped: Sequence[NumberedFinding],
    author: str = "the implementer",
) -> str:
    """The lists of a comment on a PR. Says None. for a list that has nothing in it.

    `given` holds the IDs of the findings that `author` got, and `fact_dropped` each
    finding the fact checker made a dropped candidate. Meets FR-25, FR-30, FR-62,
    FR-115 and FR-118.
    """
    not_given_lines = [
        f"- **{n.finding_id}**, a {MARK_NAMES[n.finding.mark]} from the"
        f" {n.finding.reviewer}, {where(n.finding)}: {indent(n.finding.problem)}"
        + fact_check_evidence(n.finding)
        for n in not_given(findings, given)
    ]
    sections = {
        f"Nits and pre-existing findings {author} didn't get": not_given_lines,
        "Findings to check": to_check_lines(findings),
        "Findings the fact checker settled": fact_checked_lines(findings, fact_dropped),
    }
    return (
        "\n\n".join(
            f"## {heading}\n\n" + ("\n".join(lines) if lines else NONE)
            for heading, lines in sections.items()
        )
        + "\n"
    )


def to_check_lines(findings: Sequence[NumberedFinding]) -> list[str]:
    return [
        f"- **{n.finding_id}**, from the {n.finding.reviewer}, {where(n.finding)}:"
        f" {indent(n.finding.problem)}" + fact_check_evidence(n.finding)
        for n in to_check(findings)
    ]


def fact_checked_lines(
    findings: Sequence[NumberedFinding], fact_dropped: Sequence[NumberedFinding]
) -> list[str]:
    """Each finding the fact checker marked, then each one it made a dropped
    candidate, with the label it gave it (FR-115).
    """
    outcomes = [
        (n, check, with_article(MARK_NAMES[n.finding.mark]))
        for n in findings
        if (check := n.finding.fact_check) is not None
    ]
    outcomes.extend(
        (n, check, "a dropped candidate")
        for n in fact_dropped
        if (check := n.finding.fact_check) is not None
    )
    return [
        f"- **{numbered.finding_id}**, from the {numbered.finding.reviewer},"
        f" {where(numbered.finding)}, labeled {check.reviewer_label} by its review and"
        f" {numbered.finding.label} by the fact checker, which made it {outcome}:"
        f" {indent(numbered.finding.problem)}\n\n"
        f"  Why the fact checker's label fits: {indent(check.label_reason)}"
        + fact_check_evidence(numbered.finding)
        for numbered, check, outcome in outcomes
    ]


EVIDENCE_HEADING = "What the fact checker ran or read, and what that showed"


def fact_check_evidence(finding: ReviewerFinding) -> str:
    """The fact checker's evidence, as a paragraph of a list item, or empty when the
    fact checker didn't settle the finding (FR-118).
    """
    if finding.fact_check is None:
        return ""
    return f"\n\n  {EVIDENCE_HEADING}: {indent(finding.fact_check.evidence)}"


def indent(text: str) -> str:
    """Indents each line after the first, so a blank line doesn't end the item."""
    return text.replace("\n", "\n  ")


def quote(text: str) -> str:
    """The text as a quote inside a list item, with every line quoted."""
    return "\n".join(f"  > {line}".rstrip() for line in text.splitlines())
