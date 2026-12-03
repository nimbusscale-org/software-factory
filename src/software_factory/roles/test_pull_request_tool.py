import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from mcp.client import Client
from mcp.types import TextContent

from software_factory.github.fake_github import (
    COMMENT_AUTHOR,
    REPO,
    FakeGitHub,
    FakePullRequest,
)
from software_factory.github.issue_details import IssueComment
from software_factory.github.pull_request_details import PullRequestDetails
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.pull_request_tool import (
    PULL_REQUEST_TOOL,
    github_pull_request_tool,
)
from software_factory.roles.workflow_tool import WORKFLOW_SERVER, workflow_servers

if TYPE_CHECKING:
    from software_factory.roles.workflow_tool import WorkflowTool


@dataclass(frozen=True)
class Answer:
    text: str
    is_error: bool


async def call_in(tool: WorkflowTool, number: int) -> Answer:
    """Calls the tool as the role's Claude Code does, through the workflow's server."""
    server = workflow_servers((tool,))[WORKFLOW_SERVER]
    if server["type"] != "sdk":
        message = "The tools the workflow defines run in its own process."
        raise ValueError(message)
    async with Client(server["instance"]) as client:
        result = await client.call_tool(PULL_REQUEST_TOOL, {"number": number})
    texts = [c.text for c in result.content if isinstance(c, TextContent)]
    return Answer(text="".join(texts), is_error=result.is_error)


def call(tool: WorkflowTool, number: int) -> Answer:
    return asyncio.run(call_in(tool, number))


def github_with_a_pull_request() -> FakeGitHub:
    pull_request = FakePullRequest(
        number=3,
        base="main",
        head="tiles",
        title="Add the tiles",
        body="Closes #2\n\nDraws each tile in a random order.",
    )
    github = FakeGitHub(pull_requests=[pull_request])
    github.comments[pull_request.id] = [
        "The docs turn down a random order.",
        "Closing, since the order has to follow the list.",
    ]
    return github


def test_reads_a_pull_requests_description_and_comments_through_github() -> None:
    tool = github_pull_request_tool(github_with_a_pull_request(), REPO)

    answer = call(tool, 3)

    # TD-66.
    assert not answer.is_error
    details = PullRequestDetails.model_validate_json(answer.text)
    assert details.number == 3
    assert details.title == "Add the tiles"
    assert details.body == "Closes #2\n\nDraws each tile in a random order."
    assert details.comments == [
        IssueComment(author=COMMENT_AUTHOR, body="The docs turn down a random order."),
        IssueComment(
            author=COMMENT_AUTHOR,
            body="Closing, since the order has to follow the list.",
        ),
    ]


def test_reads_every_comment_past_the_first_page() -> None:
    github = github_with_a_pull_request()
    bodies = [f"Comment {n}." for n in range(1, 251)]
    github.comments["PR_3"] = bodies
    tool = github_pull_request_tool(github, REPO)

    details = PullRequestDetails.model_validate_json(call(tool, 3).text)

    # TD-66: the tool hands back all of a PR's comments, such as a decision in the
    # newest one.
    assert [comment.body for comment in details.comments] == bodies


def test_pull_request_the_repo_doesnt_have_is_an_answer() -> None:
    tool = github_pull_request_tool(github_with_a_pull_request(), REPO)

    answer = call(tool, 9)

    # TD-66: a PR the repo doesn't have is an answer for the role, not an error, as
    # TD-60 has the issue tool answer an issue the repo doesn't have.
    assert not answer.is_error
    assert "#9" in answer.text
    assert tool.failures == []


def test_fake_hands_back_the_pull_requests_it_was_given() -> None:
    pull_request = PullRequestDetails(
        number=4,
        state="MERGED",
        title="Draw the tiles at random",
        body="Draws each tile in a random order.",
        comments=[IssueComment(author="example-owner", body="Merging.")],
    )
    tool = fake_pull_request_tool([pull_request])

    # TD-61.
    assert PullRequestDetails.model_validate_json(call(tool, 4).text) == pull_request
    missing = call(tool, 5)
    assert not missing.is_error
    assert "#5" in missing.text
