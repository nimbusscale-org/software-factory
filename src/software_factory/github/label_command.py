"""The label command: `uv run add-issue-label <owner/name> <label>`."""

import argparse
import asyncio
import sys
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.github.api import (
    GitHubError,
    GraphQL,
    Reply,
    Repo,
    ask,
    gh_graphql,
)
from software_factory.github.issue import read_label
from software_factory.github.pull_request import READ_REPO
from software_factory.github.repo_labels import create_label

if TYPE_CHECKING:
    from pydantic import JsonValue

SEARCH_LABELS = """
query SearchLabels($owner: String!, $name: String!, $label: String!) {
  repository(owner: $owner, name: $name) {
    labels(first: 100, query: $label) { nodes { name } }
  }
}
"""


# It leaves out the default branch, which GitHub gives as null for a repo with no
# commits.
class RepoWithId(Reply):
    id: str


class ReadRepoIdReply(Reply):
    repository: RepoWithId


class FoundLabel(Reply):
    name: str


class FoundLabels(Reply):
    nodes: list[FoundLabel]


class SearchedRepository(Reply):
    labels: FoundLabels


class SearchLabelsReply(Reply):
    repository: SearchedRepository


async def add_issue_label(graphql: GraphQL, repo: Repo, name: str) -> str:
    """Meets FR-689-6 and FR-689-7. Hands back the line that says what it did."""
    labels = factory_config().labels
    if name not in labels:
        message = (
            f"{name!r} isn't one of the factory's issue labels, which are"
            f" {', '.join(labels)}."
        )
        raise ValueError(message)
    if await read_label(graphql, repo, name) is not None:
        return f"{repo} already has the label {name!r}. Nothing changed."
    variables: dict[str, JsonValue] = {"owner": repo.owner, "name": repo.name}
    repository = (await ask(graphql, READ_REPO, variables, ReadRepoIdReply)).repository
    try:
        await create_label(graphql, repository.id, name, labels[name])()
    except GitHubError as error:
        # With no reply, nothing shows that GitHub refused the label.
        found = None if error.reply is None else await search(graphql, repo, name)
        if found is None:
            raise
        # GitHub can create the label and still answer with an error, such as a timeout,
        # so this doesn't say the repo had the label before.
        return f"{repo} has the label {found!r}."
    return f"Added the label {name!r} to {repo}."


async def search(graphql: GraphQL, repo: Repo, name: str) -> str | None:
    """The name of the repo's label that is `name` in any case, or None when the search
    fails or finds none."""
    variables: dict[str, JsonValue] = {
        "owner": repo.owner,
        "name": repo.name,
        "label": name,
    }
    try:
        reply = await ask(graphql, SEARCH_LABELS, variables, SearchLabelsReply)
    except GitHubError:
        return None
    # GitHub's search also gives labels that only resemble the one asked for.
    names = (label.name for label in reply.repository.labels.nodes)
    return next((n for n in names if n.casefold() == name.casefold()), None)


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
