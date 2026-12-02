import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

from claude_agent_sdk import AgentDefinition

from software_factory.evals.web_tools import query_without_web_tools
from software_factory.roles.definition import role_options
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.implementer import implementer

if TYPE_CHECKING:
    from pathlib import Path

WEB_TOOLS = {"WebSearch", "WebFetch"}


def test_role_run_leaves_out_the_web_tools_its_role_has(tmp_path: Path) -> None:
    researcher = AgentDefinition(
        description="Looks things up.",
        prompt="Look it up.",
        tools=["Read", "WebSearch", "WebFetch"],
    )
    definition = replace(
        implementer(()),
        allowed_rules=(*implementer(()).allowed_rules, "WebFetch(domain:example.com)"),
        agents={"researcher": researcher},
    )
    given = role_options(definition, tmp_path, session_id=None)
    sessions = FakeQuery([[result_message()]])

    async def read() -> None:
        async for _ in query_without_web_tools(sessions)(prompt="P", options=given):
            pass

    asyncio.run(read())

    [options] = sessions.options
    assert isinstance(options.tools, list)
    assert options.agents is not None
    agent_tools = options.agents["researcher"].tools
    assert agent_tools is not None
    # TR-53, TD-62: the role and the agents it starts have no web tool, and the web
    # tools are denied.
    assert WEB_TOOLS.isdisjoint(options.tools)
    assert not [r for r in options.allowed_tools if r.startswith("WebFetch")]
    assert set(options.disallowed_tools) >= WEB_TOOLS
    assert agent_tools == ["Read"]
    # TR-38: the role keeps every other tool, rule and option it's given.
    assert options.tools == [t for t in given.tools or [] if t not in WEB_TOOLS]
    assert set(given.disallowed_tools) <= set(options.disallowed_tools)
    assert options.model == given.model
    assert options.system_prompt == given.system_prompt
