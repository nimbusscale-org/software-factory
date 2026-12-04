"""The plan comment: the text the planning phase posts on an issue, and the reading of
an issue's plan state from its comments (TD-65)."""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from software_factory.github.api import GitHubError, Reply, ask

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pydantic import JsonValue

    from software_factory.github.api import GraphQL, Repo
    from software_factory.roles.planner import Plan

# GitHub refuses a longer comment, with "Body is too long (maximum is 65536
# characters)".
GITHUB_COMMENT_LIMIT = 65536

READ_PLAN_COMMENTS = """
query ReadPlanComments(
  $owner: String!, $name: String!, $number: Int!, $after: String
) {
  repository(owner: $owner, name: $name) {
    issue(number: $number) {
      comments(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { body url viewerDidAuthor }
      }
    }
  }
}
"""

MARKER = re.compile(r"<!-- software-factory plan: (settled|unsettled) -->")


class PlanState(StrEnum):
    SETTLED = "settled"
    UNSETTLED = "unsettled"


@dataclass(frozen=True)
class DeclinedPoint:
    """A concern or a finding that the planner declined, with its reason (FR-151)."""

    point: str
    reason: str


@dataclass(frozen=True)
class PlanComment:
    state: PlanState
    body: str
    url: str


class UnsettledPlanError(Exception):
    """The issue's plan is unsettled, so a run on it is refused (FR-127). The message
    says why, with the plan comment's link."""


class PlanCommentTooLongError(Exception):
    """The plan comment is longer than GitHub allows for a comment, so it can't be
    posted whole (FR-153)."""


def plan_comment(
    plan: Plan,
    spec_diff: str,
    declined: Sequence[DeclinedPoint],
    unsettled_reason: str | None,
) -> str:
    """The plan comment's text, for a plan whose edits to the specs are `spec_diff`.

    `unsettled_reason` is None for a settled plan, else why the plan is unsettled.
    Meets FR-151 and FR-152.
    """
    state = PlanState.SETTLED if unsettled_reason is None else PlanState.UNSETTLED
    parts = [first_line(state)]
    if unsettled_reason is not None:
        parts.append(f"**Why the plan is unsettled:** {unsettled_reason}")
    parts += [
        "## Approach",
        plan.approach,
        "## Decisions on open points",
        *decisions_text(plan),
        "## Acceptance test files",
        list_or_none([f"`{file}`" for file in plan.test_files]),
        "## Edits to the specs",
        fenced_diff(spec_diff) if spec_diff.strip() else "None.",
        "## Concerns and findings the planner declined",
        *declined_text(declined),
    ]
    comment = "\n\n".join(parts) + "\n"
    if len(comment) > GITHUB_COMMENT_LIMIT:
        message = (
            f"The plan comment is {len(comment):,} characters long, and GitHub allows"
            f" at most {GITHUB_COMMENT_LIMIT:,} in a comment, so it isn't posted."
        )
        raise PlanCommentTooLongError(message)
    return comment


def first_line(state: PlanState) -> str:
    """Meets TD-65: the marker the workflow reads, then the plan state for a person."""
    return f"<!-- software-factory plan: {state} --> **Plan state: {state}.**"


def decisions_text(plan: Plan) -> list[str]:
    if not plan.decisions:
        return ["None."]
    return [
        f"### Decision {number}\n\n**About:** {d.about}\n\n**Unclear:** {d.unclear}"
        f"\n\n**Decision:** {d.decision}"
        for number, d in enumerate(plan.decisions, start=1)
    ]


def declined_text(declined: Sequence[DeclinedPoint]) -> list[str]:
    if not declined:
        return ["None."]
    return [
        f"### Declined {number}\n\n**Point:** {d.point}\n\n**Reason:** {d.reason}"
        for number, d in enumerate(declined, start=1)
    ]


def list_or_none(items: Sequence[str]) -> str:
    return "\n".join(f"- {item}" for item in items) if items else "None."


def fenced_diff(diff: str) -> str:
    """The diff in a code block whose fence is longer than any run of backticks in it,
    so a line of the diff can't close the block."""
    longest = max((len(run) for run in re.findall(r"`+", diff)), default=0)
    fence = "`" * max(3, longest + 1)
    body = diff.rstrip("\n")
    return f"{fence}diff\n{body}\n{fence}"


class PageInfo(Reply):
    has_next_page: bool
    end_cursor: str | None


class PlanCommentNode(Reply):
    body: str
    url: str
    # True when the workflow's own GitHub account wrote the comment. An edit by
    # someone else doesn't change a comment's author.
    viewer_did_author: bool


class PlanCommentPage(Reply):
    page_info: PageInfo
    nodes: list[PlanCommentNode]


class PlanCommentsIssue(Reply):
    comments: PlanCommentPage


class PlanCommentsRepository(Reply):
    issue: PlanCommentsIssue


class ReadPlanCommentsReply(Reply):
    repository: PlanCommentsRepository


async def read_plan(
    graphql: GraphQL, repo: Repo, issue_number: int
) -> PlanComment | None:
    """The issue's plan comment, or None when it has none.

    A plan comment is a comment that the workflow's own GitHub account wrote, and whose
    first line starts with the marker. When more than one is, the newest is the plan
    comment.
    """
    newest = None
    cursor = None
    while True:
        variables: dict[str, JsonValue] = {
            "owner": repo.owner,
            "name": repo.name,
            "number": issue_number,
            "after": cursor,
        }
        reply = await ask(graphql, READ_PLAN_COMMENTS, variables, ReadPlanCommentsReply)
        page = reply.repository.issue.comments
        # GitHub lists an issue's comments oldest first, so the last match is the
        # newest.
        for node in page.nodes:
            # Anyone can comment on an issue in a public repo, so a comment another
            # account wrote could otherwise set the plan the implementer follows.
            state = plan_state(node.body) if node.viewer_did_author else None
            if state is not None:
                newest = PlanComment(state=state, body=node.body, url=node.url)
        if not page.page_info.has_next_page:
            return newest
        cursor = page.page_info.end_cursor
        if cursor is None:
            message = "A reply from GitHub has more comments to read, but no cursor."
            raise GitHubError(message)


async def settled_plan(
    graphql: GraphQL, repo: Repo, issue_number: int
) -> PlanComment | None:
    """The issue's plan comment when its plan is settled, or None when it has none.

    Raises UnsettledPlanError when the issue's plan is unsettled (FR-127).
    """
    plan = await read_plan(graphql, repo, issue_number)
    if plan is not None and plan.state is PlanState.UNSETTLED:
        message = (
            "The issue's plan is unsettled, so it waits on the owner to settle it. The"
            f" plan comment says why: {plan.url}"
        )
        raise UnsettledPlanError(message)
    return plan


def plan_state(body: str) -> PlanState | None:
    """The plan state the comment's first line holds, or None when it holds none."""
    lines = body.splitlines()
    match = MARKER.match(lines[0]) if lines else None
    return None if match is None else PlanState(match.group(1))
