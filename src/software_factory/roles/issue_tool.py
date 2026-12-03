"""The issue tool, which reads the project's issues for a role (TD-60)."""

from typing import TYPE_CHECKING, Protocol

from pydantic import Field

from software_factory.github.issue_details import IssueDetails, read_issue_details
from software_factory.roles.workflow_tool import ToolInput, WorkflowTool, workflow_tool

if TYPE_CHECKING:
    from software_factory.github.api import GraphQL, Repo

ISSUE_TOOL = "read_issue"

ISSUE_TOOL_DESCRIPTION = (
    "Reads one issue in the project's repo, by its number. Hands back the issue's"
    " state, title, body and all its comments, its parent issue, and its sub-issues."
    " A parent or sub-issue is given by its repo, as owner/name, and its number, title"
    " and state. When it's in the project's repo, read it with another call when you"
    " need more. This tool can't read an issue in another repo."
)


class IssueToolInput(ToolInput):
    number: int = Field(ge=1, description="The issue's number in the project's repo.")


class IssueReader(Protocol):
    """Reads an issue by its number, or hands back None when the repo has none."""

    async def __call__(self, number: int, /) -> IssueDetails | None: ...


def issue_tool(read: IssueReader) -> WorkflowTool:
    async def answer(tool_input: IssueToolInput) -> str:
        issue = await read(tool_input.number)
        # An answer, not an error, since a role can ask for a wrong number.
        if issue is None:
            return f"The project's repo has no issue #{tool_input.number}."
        return issue.model_dump_json(indent=2)

    return workflow_tool(ISSUE_TOOL, ISSUE_TOOL_DESCRIPTION, IssueToolInput, answer)


def github_issue_tool(graphql: GraphQL, repo: Repo) -> WorkflowTool:
    """The issue tool, reading the issues in `repo` through the workflow's GitHub
    client."""

    async def read(number: int) -> IssueDetails | None:
        return await read_issue_details(graphql, repo, number)

    return issue_tool(read)
