from typing import TYPE_CHECKING

from software_factory.roles.issue_tool import issue_tool

if TYPE_CHECKING:
    from collections.abc import Iterable

    from software_factory.github.issue_details import IssueDetails
    from software_factory.roles.workflow_tool import WorkflowTool


def fake_issue_tool(issues: Iterable[IssueDetails]) -> WorkflowTool:
    """The issue tool, answering from `issues` in place of GitHub."""
    by_number = {issue.number: issue for issue in issues}

    async def read(number: int) -> IssueDetails | None:
        return by_number.get(number)

    return issue_tool(read)
