"""What the fake GitHub uses to check a request and to refuse one, as GitHub would."""

from typing import TYPE_CHECKING

from software_factory.github.api import GitHubError

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue


def no_such_issue(number: int) -> GitHubError:
    """The error `gh_graphql` raises when the repo has no issue `number`, with GitHub's
    reply."""
    error = f"Could not resolve to an Issue with the number of {number}."
    errors: list[JsonValue] = [
        {"type": "NOT_FOUND", "path": ["repository", "issue"], "message": error}
    ]
    reply: JsonValue = {"data": {"repository": {"issue": None}}, "errors": errors}
    message = f"A request to GitHub failed: gh: {error}"
    return GitHubError(message, reply)


def no_such_pull_request(number: int) -> GitHubError:
    """The error `gh_graphql` raises when the repo has no PR `number`, with GitHub's
    reply."""
    error = f"Could not resolve to a PullRequest with the number of {number}."
    errors: list[JsonValue] = [
        {"type": "NOT_FOUND", "path": ["repository", "pullRequest"], "message": error}
    ]
    reply: JsonValue = {"data": {"repository": {"pullRequest": None}}, "errors": errors}
    message = f"A request to GitHub failed: gh: {error}"
    return GitHubError(message, reply)


class BadRequestError(Exception):
    """A request that GitHub would refuse, which is a bug in the code that sent it."""


def expect(what: str, *, holds: bool) -> None:
    if not holds:
        message = f"The request doesn't hold {what}."
        raise BadRequestError(message)


def text(variables: Mapping[str, JsonValue], name: str) -> str:
    value = variables[name]
    if not isinstance(value, str):
        message = f"{name} isn't text: {value!r}"
        raise BadRequestError(message)
    return value


def integer(variables: Mapping[str, JsonValue], name: str) -> int:
    value = variables[name]
    if not isinstance(value, int):
        message = f"{name} isn't a whole number: {value!r}"
        raise BadRequestError(message)
    return value
