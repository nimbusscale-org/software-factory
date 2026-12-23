from enum import Enum, auto
from typing import TYPE_CHECKING

from software_factory.config import StatusKey, factory_config
from software_factory.github.api import GitHubError, GraphQL, Reply, Repo, ask
from software_factory.github.changes import (
    GitHubChange,
    GitHubChangesError,
    make_change,
)
from software_factory.github.issue import Issue, post_comment

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from pydantic import JsonValue

READ_BOARD = """
query ReadBoard($owner: String!, $number: Int!) {
  repositoryOwner(login: $owner) {
    ... on ProjectV2Owner {
      projectV2(number: $number) {
        id
        title
        field(name: "Status") {
          ... on ProjectV2SingleSelectField { id options { id name color description } }
        }
      }
    }
  }
}
"""

ADD_ITEM = """
mutation AddItem($projectId: ID!, $contentId: ID!) {
  addProjectV2ItemById(input: {projectId: $projectId, contentId: $contentId}) {
    item { id }
  }
}
"""

SET_ITEM_STATUS = """
mutation SetItemStatus(
  $projectId: ID!, $itemId: ID!, $fieldId: ID!, $optionId: String!
) {
  updateProjectV2ItemFieldValue(input: {
    projectId: $projectId, itemId: $itemId, fieldId: $fieldId,
    value: {singleSelectOptionId: $optionId}
  }) {
    projectV2Item { id }
  }
}
"""


# The parent is read through the issue, since it can be in another repo.
READ_PARENT_STATUS = """
query ReadParentStatus($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    issue(number: $number) {
      parent {
        id
        projectItems(first: 100) {
          pageInfo { hasNextPage }
          nodes {
            project { id }
            fieldValueByName(name: "Status") {
              ... on ProjectV2ItemFieldSingleSelectValue { name }
            }
          }
        }
      }
    }
  }
}
"""


class Moment(Enum):
    # A sub-issue's run is past the admission phase, which moves the parent issue.
    SUB_ISSUE_ADMITTED = auto()
    RUN_STARTED = auto()
    RUN_RESUMED = auto()
    PR_OPENED = auto()
    PR_OPENED_WITH_FINDING_TO_CHECK = auto()
    PR_OPENED_WITH_PUT_BACK_ACCEPTANCE_TEST = auto()
    PR_OPENED_WITH_WRONG_ACCEPTANCE_TEST = auto()
    PR_OPENED_PART_OF_ISSUE = auto()
    RUN_ENDED_WITHOUT_PR = auto()


STATUS_AT: Mapping[Moment, StatusKey] = {
    Moment.SUB_ISSUE_ADMITTED: "in_development",  # FR-157
    Moment.RUN_STARTED: "in_development",  # FR-11
    Moment.RUN_RESUMED: "in_development",  # FR-381-9
    Moment.PR_OPENED: "in_review",  # FR-603-2
    Moment.PR_OPENED_WITH_FINDING_TO_CHECK: "needs_attention",  # FR-29
    Moment.PR_OPENED_WITH_PUT_BACK_ACCEPTANCE_TEST: "needs_attention",  # FR-597-2
    Moment.PR_OPENED_WITH_WRONG_ACCEPTANCE_TEST: "needs_attention",  # FR-120
    Moment.PR_OPENED_PART_OF_ISSUE: "needs_attention",  # FR-603-3
    Moment.RUN_ENDED_WITHOUT_PR: "needs_attention",  # FR-13
}


class StatusOption(Reply):
    id: str
    name: str
    color: str
    description: str


class StatusField(Reply):
    id: str
    options: list[StatusOption]


class Board(Reply):
    id: str
    title: str
    # None when the board has no field named Status.
    field: StatusField | None


class BoardOwner(Reply):
    project_v2: Board


class ReadBoardReply(Reply):
    repository_owner: BoardOwner


class Item(Reply):
    id: str


class AddedItem(Reply):
    item: Item


class AddItemReply(Reply):
    add_project_v2_item_by_id: AddedItem


class UpdatedItem(Reply):
    project_v2_item: Item


class SetItemStatusReply(Reply):
    update_project_v2_item_field_value: UpdatedItem


class StatusValue(Reply):
    # None on a board whose Status field isn't single-select, since GitHub then hands
    # back the value with none of the fields the query asks for.
    name: str | None = None


class ItemBoard(Reply):
    id: str


class BoardItem(Reply):
    project: ItemBoard
    # None when the item has no status.
    field_value_by_name: StatusValue | None


class BoardItemsPageInfo(Reply):
    has_next_page: bool


class BoardItems(Reply):
    page_info: BoardItemsPageInfo
    nodes: list[BoardItem]


class StatusParent(Reply):
    id: str
    project_items: BoardItems


class ParentOfIssue(Reply):
    # None when the issue has no parent issue.
    parent: StatusParent | None


class ParentRepository(Reply):
    issue: ParentOfIssue


class ReadParentStatusReply(Reply):
    repository: ParentRepository


async def read_board(graphql: GraphQL) -> tuple[Board, StatusField]:
    """The board the factory's config names (AD-18).

    It isn't looked for through a repo's links, since a repo can link to any number of
    boards.
    """
    name = factory_config().board
    variables: dict[str, JsonValue] = {"owner": name.owner, "number": name.number}
    reply = await ask(graphql, READ_BOARD, variables, ReadBoardReply)
    board = reply.repository_owner.project_v2
    if board.field is None:
        message = f"The board {board.title!r} has no Status field."
        raise GitHubError(message)
    return board, board.field


async def move_issue(graphql: GraphQL, issue: Issue, moment: Moment) -> None:
    """Moves the issue to the status the board shows at `moment`.

    Adds the issue to the board first, when it isn't on it.
    """
    board_and_field = await read_board(graphql)
    await move_on_board(graphql, board_and_field, issue.id, STATUS_AT[moment])


async def move_parent_issue(graphql: GraphQL, repo: Repo, issue: Issue) -> None:
    """Moves the issue's parent issue to In development when it's in Backlog or Ready
    on the board (FR-157)."""
    if issue.parent is None:
        return
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "number": issue.number,
    }
    reply = await ask(graphql, READ_PARENT_STATUS, variables, ReadParentStatusReply)
    parent = reply.repository.issue.parent
    if parent is None:
        return
    board_and_field = await read_board(graphql)
    board, _ = board_and_field
    items = parent.project_items
    item = next((i for i in items.nodes if i.project.id == board.id), None)
    if item is None and items.page_info.has_next_page:
        message = (
            f"The parent issue #{issue.parent.number} is on more boards than one"
            f" request reads, so its status on the board {board.title!r} isn't known."
        )
        raise GitHubError(message)
    value = None if item is None else item.field_value_by_name
    statuses = factory_config().statuses
    moving = {statuses["backlog"].name, statuses["ready"].name}
    if value is not None and value.name in moving:
        key = STATUS_AT[Moment.SUB_ISSUE_ADMITTED]
        await move_on_board(graphql, board_and_field, parent.id, key)


async def move_on_board(
    graphql: GraphQL,
    board_and_field: tuple[Board, StatusField],
    issue_id: str,
    key: StatusKey,
) -> None:
    """Moves the issue whose node ID is `issue_id` to the status whose key is `key`, and
    adds it to the board first, when it isn't on it."""
    board, field = board_and_field
    status = factory_config().statuses[key]
    option = next((o for o in field.options if o.name == status.name), None)
    if option is None:
        names = ", ".join(repr(o.name) for o in field.options)
        message = (
            f"The board {board.title!r} has no status {status.name!r}. Its statuses are"
            f" {names}. Set the board's statuses from the factory's config."
        )
        raise GitHubError(message)
    # GitHub hands back the issue's item when the issue is already on the board.
    added = await ask(
        graphql,
        ADD_ITEM,
        {"projectId": board.id, "contentId": issue_id},
        AddItemReply,
    )
    variables: dict[str, JsonValue] = {
        "projectId": board.id,
        "itemId": added.add_project_v2_item_by_id.item.id,
        "fieldId": field.id,
        "optionId": option.id,
    }
    await ask(graphql, SET_ITEM_STATUS, variables, SetItemStatusReply)


async def end_without_pr(
    graphql: GraphQL, issue: Issue, reason: str, pull_request: str | None = None
) -> Sequence[GitHubChange]:
    """Meets FR-14 and FR-13. `reason` says why the run ended, for the owner.

    `pull_request` is the URL of the run's PR when a continuation ended before its
    change was on it (FR-744-10), or None when the run opened none.

    Tries the comment and the move each, even when the other fails, and hands back
    both. When either fails, raises a `GitHubChangesError` that says which failed, and
    why (FR-161).
    """
    ended = (
        "The factory's run on this issue ended without a PR."
        if pull_request is None
        else "The continuation of the factory's run on this issue ended before its"
        f" change was on the run's PR: {pull_request}"
    )
    body = f"{ended}\n\n{reason}"
    status = factory_config().statuses[STATUS_AT[Moment.RUN_ENDED_WITHOUT_PR]]
    comment = await make_change(
        "Post the comment on the issue that says why the run ended",
        post_comment(graphql, issue.id, body),
    )
    move = await make_change(
        f"Move the issue to {status.name} on the board",
        move_issue(graphql, issue, Moment.RUN_ENDED_WITHOUT_PR),
    )
    failures = [
        (what, change.error)
        for what, change in [
            ("The comment on the issue couldn't be posted", comment),
            (f"The issue couldn't be moved to {status.name}", move),
        ]
        if change.error is not None
    ]
    if failures:
        message = "\n\n".join(f"{what}: {error}" for what, error in failures)
        raise GitHubChangesError(message, [comment, move]) from failures[0][1]
    return [comment, move]
