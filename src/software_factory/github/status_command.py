"""The status command:
`uv run update-issue-status <owner/name> <issue number> <status>`.

`<status>` is a status's key in the factory's config, with hyphens or underscores, such
as `needs-attention`.
"""

import argparse
import asyncio
import sys
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.github.api import GitHubError, GraphQL, Repo, gh_graphql
from software_factory.github.board import move_on_board, read_board
from software_factory.github.issue import read_issue

if TYPE_CHECKING:
    from software_factory.config import StatusKey


def parse_status(argument: str) -> StatusKey:
    """Meets FR-689-5."""
    statuses = factory_config().statuses
    asked = argument.replace("-", "_")
    key = next((key for key in statuses if key == asked), None)
    if key is None:
        keys = ", ".join(key.replace("_", "-") for key in statuses)
        message = f"The board has no status {argument!r}. Its statuses are {keys}."
        raise ValueError(message)
    return key


async def update_issue_status(
    graphql: GraphQL, repo: Repo, number: int, key: StatusKey
) -> None:
    """Meets FR-689-4."""
    issue = await read_issue(graphql, repo, number)
    await move_on_board(graphql, await read_board(graphql), issue.id, key)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Moves an issue to a status on the factory's board."
    )
    parser.add_argument("repo", help="the issue's repo, as owner/name")
    parser.add_argument("number", type=int, help="the issue's number")
    parser.add_argument("status", help="the status, such as needs-attention")
    arguments = parser.parse_args()
    number: int = arguments.number
    try:
        repo = Repo.parse(arguments.repo)
        key = parse_status(arguments.status)
        asyncio.run(update_issue_status(gh_graphql, repo, number, key))
    except (ValueError, GitHubError) as error:
        sys.exit(str(error))
    name = factory_config().statuses[key].name
    sys.stdout.write(f"Moved {repo}#{number} to {name} on the board.\n")
