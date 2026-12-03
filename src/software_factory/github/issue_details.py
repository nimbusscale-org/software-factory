"""What the issue tool reads from GitHub about one of the project's issues."""

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from software_factory.github.api import GitHubError, GraphQL, Reply, Repo, ask

if TYPE_CHECKING:
    from pydantic import JsonValue

# GitHub allows at most 100 sub-issues on an issue, so one page holds them all.
READ_ISSUE_DETAILS = """
query ReadIssueDetails(
  $owner: String!, $name: String!, $number: Int!, $after: String
) {
  repository(owner: $owner, name: $name) {
    issue(number: $number) {
      number title body state
      comments(first: 100, after: $after) {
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
    node = await read_page(graphql, repo, number, after=None)
    if node is None:
        return None
    first = node
    comments = list(node.comments.nodes)
    while node.comments.page_info.has_next_page:
        cursor = node.comments.page_info.end_cursor
        if cursor is None:
            message = "A reply from GitHub has more comments to read, but no cursor."
            raise GitHubError(message)
        node = await read_page(graphql, repo, number, after=cursor)
        if node is None:
            return None
        comments += node.comments.nodes
    return details(first, comments)


async def read_page(
    graphql: GraphQL, repo: Repo, number: int, after: str | None
) -> IssueDetailsNode | None:
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "number": number,
        "after": after,
    }
    try:
        reply = await ask(graphql, READ_ISSUE_DETAILS, variables, ReadIssueDetailsReply)
    except GitHubError as error:
        if is_no_such_issue(error.reply):
            return None
        raise
    return reply.repository.issue


def is_no_such_issue(reply: JsonValue) -> bool:
    """Whether GitHub's reply says only that the repo has no issue of that number."""
    try:
        errors = ErrorReply.model_validate(reply).errors
    except ValidationError:
        return False
    return bool(errors) and all(
        error.type == "NOT_FOUND" and error.path == ["repository", "issue"]
        for error in errors
    )


def details(node: IssueDetailsNode, comments: list[CommentNode]) -> IssueDetails:
    return IssueDetails(
        number=node.number,
        state=node.state,
        title=node.title,
        body=node.body,
        comments=[
            IssueComment(
                author=None if c.author is None else c.author.login, body=c.body
            )
            for c in comments
        ],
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
