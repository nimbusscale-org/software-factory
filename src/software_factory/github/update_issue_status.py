"""The status command:
`uv run update-issue-status <owner/name> <issue number> <status>`.

`<status>` is the status's key in the factory's config, with hyphens or underscores,
such as `needs-attention`.
"""

import argparse
import asyncio
import sys
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.github.api import GitHubError, Repo, gh_graphql_in_time
from software_factory.github.board import move_on_board, read_board
from software_factory.github.issue import read_issue

if TYPE_CHECKING:
    from software_factory.config import StatusKey
    from software_factory.github.api import GraphQL


def parse_status(argument: str) -> StatusKey:
    wanted = argument.replace("-", "_")
    keys = list(factory_config().statuses)
    found = next((key for key in keys if key == wanted), None)
    if found is None:
        # Meets FR-689-5.
        names = ", ".join(key.replace("_", "-") for key in keys)
        message = (
            f"{argument!r} isn't the key of one of the board's statuses, so nothing"
            f" changed. The keys are: {names}."
        )
        raise ValueError(message)
    return found


async def update_issue_status(
    graphql: GraphQL, repo: Repo, number: int, status_key: StatusKey
) -> None:
    """Meets FR-689-4."""
    issue = await read_issue(graphql, repo, number)
    await move_on_board(graphql, await read_board(graphql), issue.id, status_key)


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
        status_key = parse_status(arguments.status)
        asyncio.run(update_issue_status(gh_graphql_in_time, repo, number, status_key))
    except (ValueError, GitHubError) as error:
        sys.exit(str(error))
    name = factory_config().statuses[status_key].name
    sys.stdout.write(f"Moved issue #{number} of {repo} to {name}.\n")
