"""What the issue tool reads from GitHub about one of the project's issues, and the
reading of comments it shares with the PR tool."""

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from software_factory.github.api import GitHubError, GraphQL, Reply, Repo, ask

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from pydantic import JsonValue

# GitHub allows at most 100 sub-issues on an issue, so one page holds them all.
READ_ISSUE_DETAILS = """
query ReadIssueDetails($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    issue(number: $number) {
      number title body state
      comments(first: 100) {
        pageInfo { hasNextPage endCursor }
        nodes { author { login } body }
      }
      parent { number title state repository { nameWithOwner } }
      subIssues(first: 100) {
        nodes { number title state repository { nameWithOwner } }
      }
    }
  }
}
"""

READ_ISSUE_COMMENTS = """
query ReadIssueComments(
  $owner: String!, $name: String!, $number: Int!, $after: String!
) {
  repository(owner: $owner, name: $name) {
    issue(number: $number) {
      comments(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { author { login } body }
      }
    }
  }
}
"""

type IssueState = Literal["OPEN", "CLOSED"]


class Details(BaseModel):
    model_config = ConfigDict(frozen=True)


class IssueLink(Details):
    # As owner/name, since GitHub lets a parent or sub-issue be in another repo.
    repo: str
    number: int
    title: str
    state: IssueState


class IssueComment(Details):
    # None when GitHub gives no author.
    author: str | None
    body: str


class IssueDetails(Details):
    number: int
    state: IssueState
    title: str
    body: str
    comments: list[IssueComment]
    parent: IssueLink | None
    sub_issues: list[IssueLink]


class RepositoryNode(Reply):
    name_with_owner: str


class LinkedIssueNode(Reply):
    number: int
    title: str
    state: IssueState
    repository: RepositoryNode


class AuthorNode(Reply):
    login: str


class CommentNode(Reply):
    author: AuthorNode | None
    body: str


class PageInfo(Reply):
    has_next_page: bool
    end_cursor: str | None


class CommentPage(Reply):
    page_info: PageInfo
    nodes: list[CommentNode]


class SubIssuePage(Reply):
    nodes: list[LinkedIssueNode]


class IssueDetailsNode(Reply):
    number: int
    title: str
    body: str
    state: IssueState
    comments: CommentPage
    parent: LinkedIssueNode | None
    sub_issues: SubIssuePage


class DetailsRepository(Reply):
    issue: IssueDetailsNode


class ReadIssueDetailsReply(Reply):
    repository: DetailsRepository


class CommentsIssue(Reply):
    comments: CommentPage


class CommentsRepository(Reply):
    issue: CommentsIssue


class ReadIssueCommentsReply(Reply):
    repository: CommentsRepository


class ReplyError(Reply):
    type: str | None = None
    path: list[str | int] | None = None


class ErrorReply(Reply):
    errors: list[ReplyError]


async def read_issue_details(
    graphql: GraphQL, repo: Repo, number: int
) -> IssueDetails | None:
    """The issue whose number is `number` in `repo`, with all its comments, or None
    when the repo has none."""
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "number": number,
    }
    reply = await none_if_not_found(
        ask(graphql, READ_ISSUE_DETAILS, variables, ReadIssueDetailsReply), "issue"
    )
    if reply is None:
        return None
    node = reply.repository.issue

    async def next_page(cursor: str) -> CommentPage | None:
        request = ask(
            graphql,
            READ_ISSUE_COMMENTS,
            {**variables, "after": cursor},
            ReadIssueCommentsReply,
        )
        later = await none_if_not_found(request, "issue")
        return None if later is None else later.repository.issue.comments

    comments = await all_comments(node.comments, next_page)
    if comments is None:
        return None
    return details(node, comments)


async def all_comments(
    first: CommentPage, next_page: Callable[[str], Awaitable[CommentPage | None]]
) -> list[IssueComment] | None:
    """The comments on `first` and on each page after it, or None when `next_page`
    finds the issue or PR gone from the repo."""
    page = first
    nodes = list(page.nodes)
    while page.page_info.has_next_page:
        cursor = page.page_info.end_cursor
        if cursor is None:
            message = "A reply from GitHub has more comments to read, but no cursor."
            raise GitHubError(message)
        later = await next_page(cursor)
        if later is None:
            return None
        page = later
        nodes += page.nodes
    return [
        IssueComment(author=None if n.author is None else n.author.login, body=n.body)
        for n in nodes
    ]


async def none_if_not_found[T](request: Awaitable[T], field: str) -> T | None:
    """The request's reply, or None when the repo has nothing of that number in
    `field` of the query's `repository`, such as `issue`."""
    try:
        return await request
    except GitHubError as error:
        if is_not_found(error.reply, field):
            return None
        raise


def is_not_found(reply: JsonValue, field: str) -> bool:
    """Whether GitHub's reply says only that the repo has nothing of that number in
    `field` of the query's `repository`."""
    try:
        errors = ErrorReply.model_validate(reply).errors
    except ValidationError:
        return False
    return bool(errors) and all(
        error.type == "NOT_FOUND" and error.path == ["repository", field]
        for error in errors
    )


def details(node: IssueDetailsNode, comments: list[IssueComment]) -> IssueDetails:
    return IssueDetails(
        number=node.number,
        state=node.state,
        title=node.title,
        body=node.body,
        comments=comments,
        parent=None if node.parent is None else link(node.parent),
        sub_issues=[link(sub_issue) for sub_issue in node.sub_issues.nodes],
    )


def link(node: LinkedIssueNode) -> IssueLink:
    return IssueLink(
        repo=node.repository.name_with_owner,
        number=node.number,
        title=node.title,
        state=node.state,
    )
