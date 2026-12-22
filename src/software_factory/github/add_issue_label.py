"""The label command: `uv run add-issue-label <owner/name> <label>`."""

import argparse
import asyncio
import sys
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.github.api import GitHubError, Reply, Repo, ask, gh_graphql
from software_factory.github.issue import find_label
from software_factory.github.pull_request import READ_REPO
from software_factory.github.repo_labels import create_label

if TYPE_CHECKING:
    from pydantic import JsonValue

    from software_factory.github.api import GraphQL


# It leaves out the default branch READ_REPO also asks for, since GitHub gives null for
# it in a repo with no commits, and such a repo can still get a label.
class RepoId(Reply):
    id: str


class ReadRepoIdReply(Reply):
    repository: RepoId


async def add_issue_label(graphql: GraphQL, repo: Repo, name: str) -> str:
    """Adds the factory's issue label `name` to the repo when the repo lacks it
    (FR-689-6), and hands back a line that says what it did.

    Raises ValueError when the factory has no such issue label.
    """
    labels = factory_config().labels
    if name not in labels:
        # Meets FR-689-7.
        message = (
            f"{name!r} isn't one of the factory's issue labels, so nothing changed. The"
            f" labels are: {', '.join(labels)}."
        )
        raise ValueError(message)
    if await find_label(graphql, repo, name) is not None:
        return f"{repo} already has the label {name}, so nothing changed."
    variables: dict[str, JsonValue] = {"owner": repo.owner, "name": repo.name}
    reply = await ask(graphql, READ_REPO, variables, ReadRepoIdReply)
    await create_label(graphql, reply.repository.id, name, labels[name])()
    return f"Added the label {name} to {repo}."


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Adds one of the factory's issue labels to a repo."
    )
    parser.add_argument("repo", help="the repo, as owner/name")
    parser.add_argument("label", help="the label's name, such as from-nit")
    arguments = parser.parse_args()
    try:
        repo = Repo.parse(arguments.repo)
        line = asyncio.run(add_issue_label(gh_graphql, repo, arguments.label))
    except (ValueError, GitHubError) as error:
        sys.exit(str(error))
    sys.stdout.write(f"{line}\n")
