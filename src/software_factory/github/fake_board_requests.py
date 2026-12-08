"""The fake GitHub's handlers of the requests about its boards, each named after the
request's operation, such as `ReadBoard`."""

from typing import TYPE_CHECKING

from software_factory.github.api import GitHubError
from software_factory.github.fake_requests import expect, integer, text

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue

    from software_factory.github.fake_board import FakeBoard
    from software_factory.github.fake_github import FakeIssue


def read_board(
    boards: list[FakeBoard], variables: Mapping[str, JsonValue]
) -> JsonValue:
    number = integer(variables, "number")
    board = next((b for b in boards if b.number == number), None)
    if board is None:
        # The GitHub CLI fails on the error GitHub sends with the reply.
        message = f"Could not resolve to a ProjectV2 with the number {number}."
        raise GitHubError(message)
    node: dict[str, JsonValue] = {
        "id": board.id,
        "title": board.title,
        "field": (
            {"id": board.field_id, "options": json_options(board)}
            if board.has_status_field
            else None
        ),
    }
    return {"repositoryOwner": {"projectV2": node}}


def read_parent_status(boards: list[FakeBoard], parent: FakeIssue | None) -> JsonValue:
    """The reply to `ReadParentStatus` for an issue whose parent issue is `parent`."""
    if parent is None:
        return {"repository": {"issue": {"parent": None}}}
    nodes: list[JsonValue] = [
        {"project": {"id": board.id}, "fieldValueByName": status_value(board, parent)}
        for board in boards
        if parent.id in board.items
    ]
    items: dict[str, JsonValue] = {"pageInfo": {"hasNextPage": False}, "nodes": nodes}
    node: dict[str, JsonValue] = {"id": parent.id, "projectItems": items}
    return {"repository": {"issue": {"parent": node}}}


def add_item(board: FakeBoard, variables: Mapping[str, JsonValue]) -> JsonValue:
    expect("the board's ID", holds=text(variables, "projectId") == board.id)
    board.items.setdefault(text(variables, "contentId"), None)
    item_id = f"PVTI_{text(variables, 'contentId')}"
    return {"addProjectV2ItemById": {"item": {"id": item_id}}}


def set_item_status(board: FakeBoard, variables: Mapping[str, JsonValue]) -> JsonValue:
    expect("the field's ID", holds=text(variables, "fieldId") == board.field_id)
    item_id = text(variables, "itemId")
    option_id = text(variables, "optionId")
    expect("an option's ID", holds=option_id in {o.id for o in board.options})
    board.items[item_id.removeprefix("PVTI_")] = option_id
    return {"updateProjectV2ItemFieldValue": {"projectV2Item": {"id": item_id}}}


def status_value(board: FakeBoard, issue: FakeIssue) -> JsonValue:
    """The value of the Status field of the issue's item, as GitHub's reply gives it."""
    status = board.status_of(issue)
    return None if status is None else {"name": status}


def json_options(board: FakeBoard) -> list[JsonValue]:
    return [
        {"id": o.id, "name": o.name, "color": o.color, "description": o.description}
        for o in board.options
    ]
