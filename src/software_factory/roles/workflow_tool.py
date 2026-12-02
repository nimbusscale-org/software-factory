"""Tools the workflow defines for a role, which run in the workflow's process through
the Agent SDK's in-process MCP server."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from claude_agent_sdk import SdkMcpTool, create_sdk_mcp_server
from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from claude_agent_sdk import McpServerConfig
    from pydantic import JsonValue

WORKFLOW_SERVER = "workflow"

type Arguments = Mapping[str, object]


class ToolInput(BaseModel):
    """A workflow tool's input schema.

    Strict, so the check refuses what the JSON Schema the role gets refuses.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


@dataclass(frozen=True)
class WorkflowTool:
    name: str
    description: str
    input_schema: dict[str, JsonValue]
    # Hands back the tool's answer, as text for the role.
    call: Callable[[Arguments], Awaitable[str]]
    # Each error a call raised. Any one aborts the role's job, since the role then
    # can't do the part of its task the tool is for.
    failures: list[Exception] = field(default_factory=list, compare=False)

    @property
    def permission_rule(self) -> str:
        """The tool's name in Claude Code, which is also its permission rule."""
        return f"mcp__{WORKFLOW_SERVER}__{self.name}"


def workflow_tool[InputT: ToolInput](
    name: str,
    description: str,
    input_model: type[InputT],
    answer: Callable[[InputT], Awaitable[str]],
) -> WorkflowTool:
    """A tool whose input `input_model` checks, and which `answer` answers."""
    # Meets CS-8.
    optional = [n for n, f in input_model.model_fields.items() if not f.is_required()]
    if optional:
        message = f"Every field of a tool's input is required: {', '.join(optional)}."
        raise ValueError(message)

    async def call(arguments: Arguments) -> str:
        return await answer(input_model.model_validate(arguments))

    return WorkflowTool(
        name=name,
        description=description,
        input_schema=input_model.model_json_schema(),
        call=call,
    )


def sdk_tool(tool: WorkflowTool) -> SdkMcpTool[Arguments]:
    async def handler(arguments: Arguments) -> dict[str, JsonValue]:
        try:
            text = await tool.call(arguments)
        except Exception as error:
            tool.failures.append(error)
            # The Agent SDK hands the role the error as the tool's answer.
            raise
        return {"content": [{"type": "text", "text": text}]}

    return SdkMcpTool(
        name=tool.name,
        description=tool.description,
        input_schema=tool.input_schema,
        handler=handler,
    )


def workflow_servers(tools: tuple[WorkflowTool, ...]) -> dict[str, McpServerConfig]:
    """The MCP servers that give a role `tools`, none when it has none."""
    if not tools:
        return {}
    server = create_sdk_mcp_server(WORKFLOW_SERVER, tools=[sdk_tool(t) for t in tools])
    return {WORKFLOW_SERVER: server}
