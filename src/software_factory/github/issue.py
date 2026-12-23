from typing import TYPE_CHECKING

from software_factory.github.api import GitHubError, GraphQL, Reply, Repo, ask

if TYPE_CHECKING:
    from pydantic import JsonValue

READ_ISSUE = """
query ReadIssue($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    issue(number: $number) {
      id
      number
      title
      body
      parent { number }
      issueType { name }
      subIssues { totalCount }
    }
  }
}
"""

ADD_COMMENT = """
mutation AddComment($subjectId: ID!, $body: String!) {
  addComment(input: {subjectId: $subjectId, body: $body}) {
    commentEdge { node { id } }
  }
}
"""

UPDATE_COMMENT = """
mutation UpdateComment($id: ID!, $body: String!) {
  updateIssueComment(input: {id: $id, body: $body}) {
    issueComment { id }
  }
}
"""

READ_LAST_COMMENTS = """
query ReadLastComments($id: ID!) {
  node(id: $id) {
    ... on Issue { comments(last: 100) { nodes { id body } } }
  }
}
"""

READ_LABEL = """
query ReadLabel($owner: String!, $name: String!, $label: String!) {
  repository(owner: $owner, name: $name) { label(name: $label) { id } }
}
"""

ADD_LABELS = """
mutation AddLabels($labelableId: ID!, $labelIds: [ID!]!) {
  addLabelsToLabelable(input: {labelableId: $labelableId, labelIds: $labelIds}) {
    clientMutationId
  }
}
"""


class ParentIssue(Reply):
    number: int


class IssueType(Reply):
    name: str


class SubIssues(Reply):
    total_count: int


class Issue(Reply):
    # GitHub's node ID, which the API's mutations take.
    id: str
    number: int
    title: str
    body: str
    parent: ParentIssue | None
    # None when the issue has no issue type.
    issue_type: IssueType | None
    sub_issues: SubIssues


class IssueRepository(Reply):
    issue: Issue


class ReadIssueReply(Reply):
    repository: IssueRepository


class CommentNode(Reply):
    id: str


class CommentEdge(Reply):
    node: CommentNode


class AddedComment(Reply):
    comment_edge: CommentEdge


class AddCommentReply(Reply):
    add_comment: AddedComment


class UpdatedComment(Reply):
    issue_comment: CommentNode


class UpdateCommentReply(Reply):
    update_issue_comment: UpdatedComment


class PostedComment(Reply):
    id: str
    body: str


class LastComments(Reply):
    nodes: list[PostedComment]


class CommentedIssue(Reply):
    comments: LastComments


class ReadLastCommentsReply(Reply):
    node: CommentedIssue


class LabelId(Reply):
    id: str


class LabelRepository(Reply):
    # None when the repo has no label of that name.
    label: LabelId | None


class ReadLabelReply(Reply):
    repository: LabelRepository


class AddedLabels(Reply):
    client_mutation_id: str | None


class AddLabelsReply(Reply):
    add_labels_to_labelable: AddedLabels


async def read_issue(graphql: GraphQL, repo: Repo, number: int) -> Issue:
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "number": number,
    }
    reply = await ask(graphql, READ_ISSUE, variables, ReadIssueReply)
    return reply.repository.issue


async def post_comment(graphql: GraphQL, subject_id: str, body: str) -> str:
    """Posts a comment on the issue or PR whose node ID is `subject_id`, and hands back
    the comment's node ID."""
    variables: dict[str, JsonValue] = {"subjectId": subject_id, "body": body}
    reply = await ask(graphql, ADD_COMMENT, variables, AddCommentReply)
    return reply.add_comment.comment_edge.node.id


async def edit_comment(graphql: GraphQL, comment_id: str, body: str) -> None:
    """Puts `body` in place of the text of the comment whose node ID is `comment_id`."""
    variables: dict[str, JsonValue] = {"id": comment_id, "body": body}
    await ask(graphql, UPDATE_COMMENT, variables, UpdateCommentReply)


async def find_comment(graphql: GraphQL, issue_id: str, ending: str) -> str | None:
    """The node ID of the issue's comment whose text ends with `ending`, among its last
    100 comments, or None when none does."""
    variables: dict[str, JsonValue] = {"id": issue_id}
    reply = await ask(graphql, READ_LAST_COMMENTS, variables, ReadLastCommentsReply)
    return next(
        (c.id for c in reply.node.comments.nodes if c.body.rstrip().endswith(ending)),
        None,
    )


async def read_label(graphql: GraphQL, repo: Repo, label: str) -> LabelId | None:
    """Gives None for a label whose name differs from `label` only in case, since GitHub
    doesn't find it."""
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "label": label,
    }
    return (await ask(graphql, READ_LABEL, variables, ReadLabelReply)).repository.label


async def add_label(graphql: GraphQL, repo: Repo, issue: Issue, label: str) -> None:
    """Adds the repo's label named `label` to the issue.

    Raises GitHubError when the repo has no such label.
    """
    found = await read_label(graphql, repo, label)
    if found is None:
        message = (
            f"The repo {repo} has no label {label!r}, so the factory couldn't add it to"
            f" issue #{issue.number}. Give the repo the factory's labels with the init"
            " script."
        )
        raise GitHubError(message)
    variables: dict[str, JsonValue] = {"labelableId": issue.id, "labelIds": [found.id]}
    await ask(graphql, ADD_LABELS, variables, AddLabelsReply)
