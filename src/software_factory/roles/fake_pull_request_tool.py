from typing import TYPE_CHECKING

from software_factory.roles.pull_request_tool import pull_request_tool

if TYPE_CHECKING:
    from collections.abc import Iterable

    from software_factory.github.pull_request_details import PullRequestDetails
    from software_factory.roles.workflow_tool import WorkflowTool


def fake_pull_request_tool(pull_requests: Iterable[PullRequestDetails]) -> WorkflowTool:
    """The issue tool's reading of PRs, answering from `pull_requests` in place of
    GitHub."""
    by_number = {pull_request.number: pull_request for pull_request in pull_requests}

    async def read(number: int) -> PullRequestDetails | None:
        return by_number.get(number)

    return pull_request_tool(read)
