"""A fake GitHub for tests: it answers the workflow's GraphQL requests from its state.

Each request is answered by the handler named after the request's operation, such as
`ReadIssue`. A handler hands back the reply's data, shaped as GitHub's would be.
"""

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.github.api import Repo
from software_factory.github.fake_board import FakeBoard
from software_factory.github.fake_board_requests import (
    add_item,
    read_board,
    read_parent_status,
    set_item_status,
)
from software_factory.github.fake_comment_requests import read_last_comments
from software_factory.github.fake_label_requests import label_handlers
from software_factory.github.fake_merge_queue_requests import (
    merge_queue_handlers,
    rerun_failed_jobs,
)
from software_factory.github.fake_pull_request_update import update_handlers
from software_factory.github.fake_requests import (
    BadRequestError,
    expect,
    integer,
    no_such_issue,
    no_such_pull_request,
    text,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from pydantic import JsonValue

REPO = Repo(owner="example-org", name="example-repo")

COMMENT_AUTHOR = "example-owner"

COMMENT_PAGE_SIZE = 100

type Handler = Callable[[Mapping[str, JsonValue]], JsonValue]


@dataclass
class FakeIssue:
    number: int
    title: str
    body: str
    state: str = "OPEN"
    # The number of its parent issue, or None when it has none.
    parent: int | None = None
    # The name of its issue type, such as "Bug".
    issue_type: str = "Task"
    # The names of its labels.
    labels: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return f"I_{self.number}"


@dataclass
class FakeCheck:
    name: str
    # GitHub's conclusion, such as SUCCESS, FAILURE or TIMED_OUT, or None while it runs.
    conclusion: str | None = None
    # How many times it was asked to run again.
    reruns: int = 0


@dataclass
class FakeCommit:
    parents: list[str] = field(default_factory=list)
    checks: list[FakeCheck] = field(default_factory=list)


@dataclass
class FakePullRequest:
    number: int
    base: str
    head: str
    title: str
    body: str
    # The numbers of the issues the PR closes.
    closes: list[int] = field(default_factory=list)
    # OPEN, MERGED or CLOSED.
    state: str = "OPEN"
    # Whether its required checks have passed, so GitHub can add it to the merge queue
    # at once.
    checks_passed: bool = False
    in_merge_queue: bool = False
    auto_merge: bool = False
    # MERGEABLE, CONFLICTING or UNKNOWN.
    mergeable: str = "MERGEABLE"
    # Whether something its base branch requires is missing, such as a review.
    blocked: bool = False
    # The PR's head commit.
    head_oid: str = "0000000000000000000000000000000000000000"
    # The checks on its head commit.
    checks: list[FakeCheck] = field(default_factory=list)
    # Its timeline items, as GitHub's GraphQL API gives them, handed back as they are.
    timeline: list[JsonValue] = field(default_factory=list)

    @property
    def id(self) -> str:
        return f"PR_{self.number}"


@dataclass
class FakeGitHub:
    issues: list[FakeIssue] = field(default_factory=list)
    boards: list[FakeBoard] = field(default_factory=lambda: [FakeBoard()])
    # None for a repo with no commits.
    default_branch: str | None = "main"
    # Whether the default branch requires the merge queue.
    requires_merge_queue: bool = False
    pull_requests: list[FakePullRequest] = field(default_factory=list)
    # Each commit that isn't a PR's head, such as a merge queue's merge commit, by its
    # oid.
    commits: dict[str, FakeCommit] = field(default_factory=dict)
    # The comments on each issue or PR, by its node ID.
    comments: dict[str, list[str]] = field(default_factory=dict)
    # The operations whose replies don't fit their schemas, such as `ReadIssue`.
    broken: set[str] = field(default_factory=set)
    # The name of each operation asked for, in order.
    operations: list[str] = field(default_factory=list)
    # The name of each operation asked for that is a mutation, in order.
    mutations: list[str] = field(default_factory=list)
    # The names of the repo's labels.
    labels: list[str] = field(default_factory=lambda: list(factory_config().labels))

    async def __call__(
        self, query: str, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        match = re.search(r"\b(query|mutation)\s+(\w+)", query)
        if match is None:
            message = f"A request with no operation name: {query}"
            raise BadRequestError(message)
        kind, operation = match.groups()
        self.operations.append(operation)
        if kind == "mutation":
            self.mutations.append(operation)
        if operation in self.broken:
            return {"data": {"unexpected": True}}
        handlers: dict[str, Handler] = {
            "ReadIssue": self.read_issue,
            "ReadIssueDetails": self.read_issue_details,
            "ReadIssueComments": self.read_issue_comments,
            "AddComment": self.add_comment,
            "ReadLastComments": lambda v: read_last_comments(self.comments, v),
            "ReadLabel": self.read_label,
            "AddLabels": self.add_labels,
            "ReadBoard": lambda v: read_board(self.boards, v),
            "ReadParentStatus": self.read_parent_status,
            "AddItem": lambda v: add_item(self.board, v),
            "SetItemStatus": lambda v: set_item_status(self.board, v),
            "ReadRepo": self.read_repo,
            "CreatePullRequest": self.create_pull_request,
            "ReadPullRequest": self.read_pull_request,
            "ReadPullRequestToPlan": self.read_pull_request_to_plan,
            "ReadPullRequestDetails": self.read_pull_request_details,
            "ReadPullRequestComments": self.read_pull_request_comments,
            **label_handlers(self.labels),
            **merge_queue_handlers(self),
            **update_handlers(self),
        }
        return {"data": handlers[operation](variables)}

    async def post(self, path: str) -> JsonValue:
        return rerun_failed_jobs(self, str(REPO), path)

    @property
    def board(self) -> FakeBoard:
        """The board the factory's config names."""
        number = factory_config().board.number
        return next(board for board in self.boards if board.number == number)

    def issue(self, number: int) -> FakeIssue:
        return next(issue for issue in self.issues if issue.number == number)

    def read_issue(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        issue = self.issue(integer(variables, "number"))
        node: dict[str, JsonValue] = {
            "id": issue.id,
            "number": issue.number,
            "title": issue.title,
            "body": issue.body,
            "parent": self.parent_node(issue),
            "issueType": {"name": issue.issue_type},
            "subIssues": {"totalCount": len(self.sub_issues(issue))},
        }
        return {"repository": {"issue": node}}

    def sub_issues(self, issue: FakeIssue) -> list[FakeIssue]:
        return [i for i in self.issues if i.parent == issue.number]

    def parent_node(self, issue: FakeIssue) -> JsonValue:
        return None if issue.parent is None else {"number": issue.parent}

    def read_issue_details(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        issue = self.issue_or_error(integer(variables, "number"))
        parent = None if issue.parent is None else self.issue(issue.parent)
        sub_issues = self.sub_issues(issue)
        node: dict[str, JsonValue] = {
            "number": issue.number,
            "title": issue.title,
            "body": issue.body,
            "state": issue.state,
            "comments": self.comment_page(issue.id, start=0),
            "parent": None if parent is None else issue_link(parent),
            "subIssues": {"nodes": [issue_link(i) for i in sub_issues]},
        }
        return {"repository": {"issue": node}}

    def read_issue_comments(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        issue = self.issue_or_error(integer(variables, "number"))
        page = self.comment_page(issue.id, start=int(text(variables, "after")))
        return {"repository": {"issue": {"comments": page}}}

    def issue_or_error(self, number: int) -> FakeIssue:
        issue = next((i for i in self.issues if i.number == number), None)
        if issue is None:
            raise no_such_issue(number)
        return issue

    def comment_page(self, node_id: str, start: int) -> JsonValue:
        bodies = self.comments.get(node_id, [])
        end = start + COMMENT_PAGE_SIZE
        comments: list[JsonValue] = [
            {"author": {"login": COMMENT_AUTHOR}, "body": body}
            for body in bodies[start:end]
        ]
        page_info: dict[str, JsonValue] = {
            "hasNextPage": end < len(bodies),
            "endCursor": str(end) if comments else None,
        }
        return {"pageInfo": page_info, "nodes": comments}

    def add_comment(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        subject_comments = self.comments.setdefault(text(variables, "subjectId"), [])
        subject_comments.append(text(variables, "body"))
        node_id = f"IC_{len(subject_comments)}"
        return {"addComment": {"commentEdge": {"node": {"id": node_id}}}}

    def read_label(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        name = text(variables, "label")
        label: JsonValue = {"id": f"LA_{name}"} if name in self.labels else None
        return {"repository": {"label": label}}

    def add_labels(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        issue_id = text(variables, "labelableId")
        issue = next(i for i in self.issues if i.id == issue_id)
        label_ids = variables["labelIds"]
        if not isinstance(label_ids, list):
            message = f"labelIds isn't a list: {label_ids!r}"
            raise BadRequestError(message)
        for label_id in label_ids:
            name = str(label_id).removeprefix("LA_")
            expect("a label of the repo", holds=name in self.labels)
            # GitHub leaves a label the issue already has as it is.
            if name not in issue.labels:
                issue.labels.append(name)
        return {"addLabelsToLabelable": {"clientMutationId": None}}

    def read_parent_status(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        issue = self.issue_or_error(integer(variables, "number"))
        parent = None if issue.parent is None else self.issue(issue.parent)
        return read_parent_status(self.boards, parent)

    def read_repo(self, _: Mapping[str, JsonValue]) -> JsonValue:
        name = self.default_branch
        branch: JsonValue = None if name is None else {"name": name}
        return {"repository": {"id": "R_repo", "defaultBranchRef": branch}}

    def create_pull_request(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        expect("the repo's ID", holds=text(variables, "repositoryId") == "R_repo")
        pull_request = FakePullRequest(
            number=100 + len(self.pull_requests),
            base=text(variables, "base"),
            head=text(variables, "head"),
            title=text(variables, "title"),
            body=text(variables, "body"),
        )
        self.pull_requests.append(pull_request)
        url = f"https://github.com/{REPO}/pull/{pull_request.number}"
        node: dict[str, JsonValue] = {
            "id": pull_request.id,
            "number": pull_request.number,
            "url": url,
        }
        return {"createPullRequest": {"pullRequest": node}}

    def read_pull_request(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        number = integer(variables, "number")
        pull_request = next(p for p in self.pull_requests if p.number == number)
        closing = [self.issue(n) for n in pull_request.closes]
        nodes: list[JsonValue] = [
            {
                "number": issue.number,
                "body": issue.body,
                "parent": self.parent_node(issue),
            }
            for issue in closing[:1]
        ]
        node: dict[str, JsonValue] = {
            "id": pull_request.id,
            "number": pull_request.number,
            "url": f"https://github.com/{REPO}/pull/{pull_request.number}",
            "baseRefName": pull_request.base,
            "body": pull_request.body,
            "closingIssuesReferences": {"totalCount": len(closing), "nodes": nodes},
        }
        return {"repository": {"pullRequest": node}}

    def read_pull_request_to_plan(
        self, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        pull_request = self.pull_request_or_error(integer(variables, "number"))
        node: dict[str, JsonValue] = {
            "id": pull_request.id,
            "number": pull_request.number,
            "baseRefName": pull_request.base,
            "headRefName": pull_request.head,
            "body": pull_request.body,
        }
        return {"repository": {"pullRequest": node}}

    def read_pull_request_details(
        self, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        pull_request = self.pull_request_or_error(integer(variables, "number"))
        node: dict[str, JsonValue] = {
            "number": pull_request.number,
            "title": pull_request.title,
            "body": pull_request.body,
            "state": pull_request.state,
            "comments": self.comment_page(pull_request.id, start=0),
        }
        return {"repository": {"pullRequest": node}}

    def read_pull_request_comments(
        self, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        pull_request = self.pull_request_or_error(integer(variables, "number"))
        page = self.comment_page(pull_request.id, start=int(text(variables, "after")))
        return {"repository": {"pullRequest": {"comments": page}}}

    def pull_request_or_error(self, number: int) -> FakePullRequest:
        pull_request = next((p for p in self.pull_requests if p.number == number), None)
        if pull_request is None:
            raise no_such_pull_request(number)
        return pull_request


def issue_link(issue: FakeIssue) -> JsonValue:
    return {
        "number": issue.number,
        "title": issue.title,
        "state": issue.state,
        "repository": {"nameWithOwner": str(REPO)},
    }
