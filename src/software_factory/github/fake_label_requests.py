"""The fake GitHub's handlers of the requests that search and create a repo's labels."""

from typing import TYPE_CHECKING

from software_factory.github.api import GitHubError
from software_factory.github.fake_requests import expect, text

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from pydantic import JsonValue


def label_handlers(
    labels: list[str],
) -> dict[str, Callable[[Mapping[str, JsonValue]], JsonValue]]:
    """The handlers by operation, for a repo whose labels' names are `labels`."""
    return {
        "SearchLabels": lambda v: search_labels(labels, v),
        "CreateLabel": lambda v: create_label(labels, v),
    }


def search_labels(labels: list[str], variables: Mapping[str, JsonValue]) -> JsonValue:
    asked = text(variables, "label").casefold()
    nodes: list[JsonValue] = [
        {"name": name} for name in labels if asked in name.casefold()
    ]
    return {"repository": {"labels": {"nodes": nodes}}}


def create_label(labels: list[str], variables: Mapping[str, JsonValue]) -> JsonValue:
    expect("the repo's ID", holds=text(variables, "repositoryId") == "R_repo")
    name = text(variables, "name")
    # As GitHub does, it takes names that differ only in case as the same.
    if name.casefold() in {label.casefold() for label in labels}:
        error = "Name has already been taken"
        reply: JsonValue = {
            "data": {"createLabel": None},
            "errors": [{"path": ["createLabel"], "message": error}],
        }
        message = f"A request to GitHub failed: gh: {error}"
        raise GitHubError(message, reply)
    labels.append(name)
    return {"createLabel": {"label": {"id": f"LA_{name}"}}}
