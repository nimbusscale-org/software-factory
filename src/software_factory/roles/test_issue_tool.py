import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import pytest
from claude_agent_sdk import ClaudeAgentOptions, Message, query
from mcp.client import Client
from mcp.types import TextContent

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.github.api import GitHubError
from software_factory.github.fake_github import (
    COMMENT_AUTHOR,
    REPO,
    FakeGitHub,
    FakeIssue,
)
from software_factory.github.issue_details import (
    IssueComment,
    IssueDetails,
    IssueLink,
)
from software_factory.roles.definition import (
    OPUS,
    ResultModel,
    RoleDefinition,
    role_options,
)
from software_factory.roles.fake_agent_sdk import ReplayTransport, result_message
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.issue_tool import github_issue_tool
from software_factory.roles.role_result import RoleFailedError
from software_factory.roles.run import RoleRunner
from software_factory.roles.views import role_view
from software_factory.roles.workflow_tool import (
    WORKFLOW_SERVER,
    ToolInput,
    workflow_servers,
    workflow_tool,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Mapping

    from claude_agent_sdk import McpServerConfig
    from pydantic import JsonValue

    from software_factory.roles.workflow_tool import WorkflowTool

ISSUE_TOOL = "mcp__workflow__read_issue"


class CheckResult(ResultModel):
    status: Literal["done"]


def checker(tool: WorkflowTool) -> RoleDefinition[CheckResult]:
    return RoleDefinition(
        name="checker",
        model=OPUS,
        effort="high",
        prompt="Check the findings.",
        tools=(),
        allowed_rules=(),
        turn_budget=10,
        result_model=CheckResult,
        prompt_cache_ttl="5m",
        workflow_tools=(tool,),
    )


@dataclass(frozen=True)
class Answer:
    text: str
    is_error: bool


async def call_in(server: McpServerConfig, number: JsonValue) -> Answer:
    """Calls the issue tool on `server`, as the role's Claude Code does."""
    if server["type"] != "sdk":
        message = "The tools the workflow defines run in its own process."
        raise ValueError(message)
    async with Client(server["instance"]) as client:
        result = await client.call_tool("read_issue", {"number": number})
    texts = [c.text for c in result.content if isinstance(c, TextContent)]
    return Answer(text="".join(texts), is_error=result.is_error)


def call(tool: WorkflowTool, number: JsonValue) -> Answer:
    server = workflow_servers((tool,))[WORKFLOW_SERVER]
    return asyncio.run(call_in(server, number))


def github_with_issues() -> FakeGitHub:
    github = FakeGitHub(
        issues=[
            FakeIssue(5, "The fact checker", "The plan."),
            FakeIssue(7, "The issue tool", "Read issues.", parent=5),
            FakeIssue(8, "The fake", "A fake.", state="CLOSED", parent=7),
        ]
    )
    github.comments["I_7"] = ["Use the issue's number only."]
    return github


def test_role_definition_carries_the_issue_tool() -> None:
    tool = github_issue_tool(github_with_issues(), REPO)

    options = role_options(checker(tool), Path("/check"), session_id=None)

    # TD-60.
    servers = options.mcp_servers
    assert isinstance(servers, dict)
    assert servers[WORKFLOW_SERVER]["type"] == "sdk"
    assert ISSUE_TOOL in options.allowed_tools


def test_view_file_shows_the_issue_tool() -> None:
    tool = github_issue_tool(github_with_issues(), REPO)

    view = role_view(checker(tool))

    # CS-6.
    assert f"### `{ISSUE_TOOL}`" in view
    assert tool.description in view
    assert json.dumps(tool.input_schema, indent=2) in view


def test_reads_an_issue_through_github() -> None:
    tool = github_issue_tool(github_with_issues(), REPO)

    answer = call(tool, 7)

    # TD-60.
    assert not answer.is_error
    assert IssueDetails.model_validate_json(answer.text) == IssueDetails(
        number=7,
        state="OPEN",
        title="The issue tool",
        body="Read issues.",
        comments=[
            IssueComment(author=COMMENT_AUTHOR, body="Use the issue's number only.")
        ],
        parent=IssueLink(
            repo=str(REPO), number=5, title="The fact checker", state="OPEN"
        ),
        sub_issues=[
            IssueLink(repo=str(REPO), number=8, title="The fake", state="CLOSED")
        ],
    )


def test_reads_every_comment_past_the_first_page() -> None:
    github = github_with_issues()
    bodies = [f"Comment {n}." for n in range(1, 251)]
    github.comments["I_7"] = bodies
    tool = github_issue_tool(github, REPO)

    issue = IssueDetails.model_validate_json(call(tool, 7).text)

    # TD-60: the issue tool hands back all of an issue's comments, such as a decision
    # in the newest one.
    assert [comment.body for comment in issue.comments] == bodies
    assert github.operations == [
        "ReadIssueDetails",
        "ReadIssueComments",
        "ReadIssueComments",
    ]


def test_number_written_with_a_fraction_of_zero_reads_the_issue() -> None:
    tool = github_issue_tool(github_with_issues(), REPO)

    answer = call(tool, 7.0)

    # Bug: a number the tool's JSON Schema allows, such as 7.0, failed the check of
    # the tool's input, which aborted the role's job.
    assert IssueDetails.model_validate_json(answer.text).number == 7
    assert tool.failures == []


def test_issue_the_repo_doesnt_have_is_an_answer() -> None:
    tool = github_issue_tool(github_with_issues(), REPO)

    answer = call(tool, 9)

    # TD-60: an issue the repo doesn't have is an answer for the role, not an error.
    assert answer == Answer(text="The project's repo has no issue #9.", is_error=False)
    assert tool.failures == []


def test_fake_hands_back_the_issues_it_was_given() -> None:
    issue = IssueDetails(
        number=3,
        state="CLOSED",
        title="Done",
        body="",
        comments=[],
        parent=None,
        sub_issues=[],
    )
    tool = fake_issue_tool([issue])

    # TD-61.
    assert IssueDetails.model_validate_json(call(tool, 3).text) == issue
    assert call(tool, 4).text == "The project's repo has no issue #4."


class Input(ToolInput):
    number: int | None = None


def test_tool_input_with_a_field_that_isnt_required_is_refused() -> None:
    async def answer(_: Input) -> str:
        return ""

    # CS-8.
    with pytest.raises(ValueError, match="required: number"):
        workflow_tool("read", "Reads.", Input, answer)


@dataclass
class ToolCallingQuery:
    """A role's session that calls the issue tool once, then hands back its result."""

    number: int

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        return self.messages(prompt, options)

    async def messages(
        self, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        servers = options.mcp_servers
        if not isinstance(servers, dict):
            message = "The options hold no MCP servers."
            raise TypeError(message)
        await call_in(servers[WORKFLOW_SERVER], self.number)
        transport = ReplayTransport(
            [result_message(structured_output={"status": "done"})]
        )
        async for sent in query(prompt=prompt, options=options, transport=transport):
            yield sent


def run_checker(github: FakeGitHub, number: int) -> CheckResult:
    definition = checker(github_issue_tool(github, REPO))
    runner = RoleRunner(ToolCallingQuery(number))
    user = FAKE_ROLE_USERS.implementer
    outcome = asyncio.run(runner.start(definition, "Check.", Path("/check"), user))
    return outcome.result


def test_role_that_read_an_issue_hands_back_its_result() -> None:
    result = run_checker(github_with_issues(), 7)

    # TD-60: a role that reads an issue through the issue tool hands back its result.
    assert result == CheckResult(status="done")


def test_reply_that_doesnt_fit_its_schema_aborts_the_job() -> None:
    github = github_with_issues()
    github.broken.add("ReadIssueDetails")

    # TR-14, FR-645-1.
    with pytest.raises(RoleFailedError, match="read_issue failed: A reply from GitHub"):
        run_checker(github, 7)


def test_repo_github_cant_find_fails_the_tool() -> None:
    async def no_repo(_query: str, _variables: Mapping[str, JsonValue]) -> JsonValue:
        error = "Could not resolve to a Repository with the name 'example-repo'."
        errors: list[JsonValue] = [
            {"type": "NOT_FOUND", "path": ["repository"], "message": error}
        ]
        reply: JsonValue = {"data": {"repository": None}, "errors": errors}
        message = f"A request to GitHub failed: gh: {error}"
        raise GitHubError(message, reply)

    tool = github_issue_tool(no_repo, REPO)

    answer = call(tool, 7)

    # TR-31: only an issue the repo doesn't have is an answer. The tool keeps any
    # other failure, so it aborts the job.
    assert answer.is_error
    assert [str(error) for error in tool.failures] == [answer.text]
