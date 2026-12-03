"""Leaving web search and web fetch out of role runs and skill runs (TD-62)."""

from dataclasses import replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, Message

    from software_factory.roles.run import Query

WEB_TOOLS = ("WebSearch", "WebFetch")


def without_web_tools(options: ClaudeAgentOptions) -> ClaudeAgentOptions:
    """The options, with each web tool denied, and taken out of each list of tools or
    allow rules they give the session or an agent it may start.

    A preset of tools, or an agent given no list of tools, keeps the web tools in it,
    and the deny rules are what leave them out.
    """
    tools = options.tools
    if isinstance(tools, list):
        tools = [t for t in tools if t not in WEB_TOOLS]
    agents = options.agents
    if agents is not None:
        agents = {name: agent_without_web_tools(a) for name, a in agents.items()}
    return replace(
        options,
        tools=tools,
        allowed_tools=[r for r in options.allowed_tools if not is_web_rule(r)],
        # Claude Code applies a deny rule to the agents a session starts too.
        disallowed_tools=[*options.disallowed_tools, *WEB_TOOLS],
        agents=agents,
    )


def agent_without_web_tools(agent: AgentDefinition) -> AgentDefinition:
    if agent.tools is None:
        return agent
    return replace(agent, tools=[t for t in agent.tools if t not in WEB_TOOLS])


def is_web_rule(rule: str) -> bool:
    """Whether the permission rule is about a web tool, such as `WebFetch` or
    `WebFetch(domain:example.com)`."""
    return rule.split("(", maxsplit=1)[0] in WEB_TOOLS


def query_without_web_tools(query: Query) -> Query:
    """A query that starts each session with no web tool, whatever options it's
    given."""

    def without(*, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
        return query(prompt=prompt, options=without_web_tools(options))

    return without
