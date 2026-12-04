"""The issue tool's reading of the project's PRs, as a tool of its own (TD-66)."""

from typing import TYPE_CHECKING, Protocol

from pydantic import Field

from software_factory.github.pull_request_details import (
    PullRequestDetails,
    read_pull_request_details,
)
from software_factory.roles.workflow_tool import ToolInput, WorkflowTool, workflow_tool

if TYPE_CHECKING:
    from software_factory.github.api import GraphQL, Repo

PULL_REQUEST_TOOL = "read_pull_request"

PULL_REQUEST_TOOL_DESCRIPTION = (
    "Reads one PR in the project's repo, by its number. Hands back the PR's state"
    " (OPEN, CLOSED or MERGED), title, description and all the comments in its"
    " conversation. It doesn't hand back the PR's diff, its reviews, such as an"
    " approval or a request for changes with its summary, or the comments on lines"
    " of code. This tool can't read a PR in another repo."
)


class PullRequestToolInput(ToolInput):
    number: int = Field(ge=1, description="The PR's number in the project's repo.")


class PullRequestReader(Protocol):
    """Reads a PR by its number, or hands back None when the repo has none."""

    async def __call__(self, number: int, /) -> PullRequestDetails | None: ...


def pull_request_tool(read: PullRequestReader) -> WorkflowTool:
    async def answer(tool_input: PullRequestToolInput) -> str:
        pull_request = await read(tool_input.number)
        # An answer, not an error, since a role can ask for a wrong number.
        if pull_request is None:
            return f"The project's repo has no PR #{tool_input.number}."
        return pull_request.model_dump_json(indent=2)

    return workflow_tool(
        PULL_REQUEST_TOOL, PULL_REQUEST_TOOL_DESCRIPTION, PullRequestToolInput, answer
    )


def github_pull_request_tool(graphql: GraphQL, repo: Repo) -> WorkflowTool:
    """The issue tool's reading of PRs, reading the PRs in `repo` through the
    workflow's GitHub client."""

    async def read(number: int) -> PullRequestDetails | None:
        return await read_pull_request_details(graphql, repo, number)

    return pull_request_tool(read)
