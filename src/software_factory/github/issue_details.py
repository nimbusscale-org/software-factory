"""What the issue tool reads from GitHub about one of the project's issues."""

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from software_factory.github.api import GitHubError, GraphQL, Reply, Repo, ask

if TYPE_CHECKING:
    from pydantic import JsonValue

# GitHub allows at most 100 sub-issues on an issue, so one page holds them all.
READ_ISSUE_DETAILS = """
query ReadIssueDetails($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    issue(number: $number) {
      number title body state
      comments(first: 100) { totalCount nodes { author { login } body } }
      parent { number title state }
      subIssues(first: 100) { nodes { number title state } }
    }
  }
}
"""

type IssueState = Literal["OPEN", "CLOSED"]


class Details(BaseModel):
    model_config = ConfigDict(frozen=True)


class IssueLink(Details):
    """A parent or sub-issue, which the issue tool reads with a call of its own."""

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
    # How many comments came after the first 100, which `comments` leaves out.
    comments_left_out: int
    parent: IssueLink | None
    sub_issues: list[IssueLink]


class LinkedIssueNode(Reply):
    number: int
    title: str
    state: IssueState


class AuthorNode(Reply):
    login: str


class CommentNode(Reply):
    author: AuthorNode | None
    body: str


class CommentPage(Reply):
    total_count: int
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
    """The issue whose number is `number` in `repo`, or None when the repo has none."""
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "number": number,
    }
    try:
        reply = await ask(graphql, READ_ISSUE_DETAILS, variables, ReadIssueDetailsReply)
    except GitHubError as error:
        if is_no_such_issue(error.reply):
            return None
        raise
    return details(reply.repository.issue)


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


def details(node: IssueDetailsNode) -> IssueDetails:
    comments = node.comments
    return IssueDetails(
        number=node.number,
        state=node.state,
        title=node.title,
        body=node.body,
        comments=[
            IssueComment(
                author=None if c.author is None else c.author.login, body=c.body
            )
            for c in comments.nodes
        ],
        comments_left_out=comments.total_count - len(comments.nodes),
        parent=None if node.parent is None else link(node.parent),
        sub_issues=[link(sub_issue) for sub_issue in node.sub_issues.nodes],
    )


def link(node: LinkedIssueNode) -> IssueLink:
    return IssueLink(number=node.number, title=node.title, state=node.state)
