"""Each role's view file, which shows what the role is given (CS-6).

Rewrite the files with `uv run write-role-views`.
"""

import json
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.roles.decision_reviewer import decision_reviewer
from software_factory.roles.definition import (
    ResultModel,
    RoleDefinition,
    role_options,
)
from software_factory.roles.doc_reviewer import doc_reviewer
from software_factory.roles.edit_approvals import APPROVED_TOOLS
from software_factory.roles.edit_guard import EDIT_TOOLS
from software_factory.roles.fact_checker import fact_checker
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.fix_validator import fix_validator
from software_factory.roles.implementer import implementer
from software_factory.roles.plan_reviewer import plan_reviewer
from software_factory.roles.planner import planner
from software_factory.roles.quality_reviewer import (
    UNCOMMITTED_CHANGES,
    quality_reviewer,
)
from software_factory.roles.shell_limit import allowed_commands

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from claude_agent_sdk import AgentDefinition

    from software_factory.roles.workflow_tool import WorkflowTool

VIEWS_FOLDER = Path(__file__).parent

# Stands for the working copy or review copy, since a role runs in a new folder each
# time.
ROLE_FOLDER = Path("/role-folder")

# Stands for a run's acceptance test files, so the implementer's view shows what it
# gets in a run that has them, such as the prompt's section on them and the hook that
# refuses edits to them.
ACCEPTANCE_TEST_FILES = ("<each acceptance test file>",)


def role_views() -> dict[str, str]:
    """Each view file's name, and the text it should hold."""
    return {
        "implementer.view.md": role_view(implementer(ACCEPTANCE_TEST_FILES)),
        "quality-reviewer.view.md": role_view(quality_reviewer(UNCOMMITTED_CHANGES)),
        # With the section for an issue with a parent issue, since a prompt without it
        # is the same prompt with less.
        "doc-reviewer.view.md": role_view(
            doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=True)
        ),
        "decision-reviewer.view.md": role_view(
            decision_reviewer(UNCOMMITTED_CHANGES, fake_issue_tool(()))
        ),
        "fact-checker.view.md": role_view(fact_checker((), fake_issue_tool(()))),
        "fix-validator.view.md": role_view(fix_validator(())),
        "planner.view.md": role_view(
            planner(fake_issue_tool(()), fake_pull_request_tool(()))
        ),
        "plan-reviewer.view.md": role_view(
            plan_reviewer(fake_issue_tool(()), fake_pull_request_tool(()))
        ),
    }


def role_view[ResultT: ResultModel](definition: RoleDefinition[ResultT]) -> str:
    options = role_options(definition, ROLE_FOLDER, session_id=None)
    turn_cap = f"{options.max_turns} turns, from the factory's default turn budget"
    schema = json.dumps(options.output_format, indent=2)
    lines = [
        f"# What the {definition.name} is given",
        "",
        (
            "Written by `uv run write-role-views`, from the options the role starts"
            " with. Don't edit it by hand."
        ),
        "",
        f"Model: `{options.model}`. Effort: `{options.effort}`. Turn cap: {turn_cap}.",
        "",
        f"Thinking: `{json.dumps(options.thinking)}`.",
        "",
        "## Tools",
        "",
        code_list(options.tools if isinstance(options.tools, list) else []),
        "",
        "## Tools the workflow defines",
        "",
        *workflow_tool_lines(definition.workflow_tools),
        "## Permission rules",
        "",
        f"- Permission mode: `{options.permission_mode}`.",
        f"- Allowed: {code_list(options.allowed_tools)}.",
        f"- Denied: {code_list(options.disallowed_tools)}.",
        f"- Shell: {shell_text(definition)}.",
        *approval_lines(definition),
        *edit_lines(definition),
        "",
        "## Settings",
        "",
        f"- Setting sources: {code_list(options.setting_sources or []) or 'none'}.",
        f"- Settings: {code_list(filter(None, [options.settings])) or 'none'}.",
        f"- Plugins: {code_list(plugin['path'] for plugin in options.plugins)}.",
        f"- Skills: {code_list(options.skills or [])}.",
        f"- Environment: {code_list(f'{k}={v}' for k, v in options.env.items())}.",
        f"- Verbatim prompts: {'on' if options.verbatim_prompts else 'off'}.",
        "",
        "## System prompt",
        "",
        "Claude Code's own system prompt, with this added at its end:",
        "",
        "````text",
        definition.prompt.rstrip("\n"),
        "````",
        "",
        "## Agents",
        "",
        *agent_lines(options.agents or {}),
        "## Output format",
        "",
        "```json",
        schema,
        "```",
        "",
    ]
    return "\n".join(lines)


def agent_lines(agents: Mapping[str, AgentDefinition]) -> list[str]:
    """The view's lines on each agent the role may start, ending in a blank line."""
    if not agents:
        return ["None.", ""]
    lines: list[str] = []
    for name, agent in agents.items():
        lines += [
            f"### `{name}`",
            "",
            f"Model: `{agent.model}`.",
            "",
            f"Tools: {code_list(agent.tools or [])}.",
            "",
            f"Description: {agent.description}",
            "",
            "Prompt:",
            "",
            "````text",
            agent.prompt.rstrip("\n"),
            "````",
            "",
        ]
    return lines


def workflow_tool_lines(tools: tuple[WorkflowTool, ...]) -> list[str]:
    """The view's lines on each tool the workflow defines for the role, ending in a
    blank line."""
    if not tools:
        return ["None.", ""]
    lines: list[str] = []
    for tool in tools:
        lines += [
            f"### `{tool.permission_rule}`",
            "",
            "Runs in the workflow's process.",
            "",
            f"Description: {tool.description}",
            "",
            "Input schema:",
            "",
            "```json",
            json.dumps(tool.input_schema, indent=2),
            "```",
            "",
        ]
    return lines


def shell_text[ResultT: ResultModel](definition: RoleDefinition[ResultT]) -> str:
    commands = allowed_commands(definition.tools, definition.allowed_rules)
    if commands is None:
        return "no limit beyond the rules above"
    allowed = code_list(commands) or "no command"
    return (
        f"a PreToolUse hook refuses every command but {allowed}; it also refuses a"
        " git command with `--output`, or with a backslash, brace or glob character"
        " outside quotes"
    )


def approval_lines[ResultT: ResultModel](
    definition: RoleDefinition[ResultT],
) -> list[str]:
    if not definition.edits_every_file:
        return []
    tools = " or ".join(f"`{tool}`" for tool in APPROVED_TOOLS)
    line = (
        "- Approvals: Claude Code asks a callback of the workflow's about each call"
        " that needs an approval, such as an edit of a file on Claude Code's own list"
        f" of protected paths. The callback allows an {tools} of a file in the role's"
        " folder, outside its `.git`, and goes by the path that links lead to. It"
        " refuses every other call, and the session goes on."
    )
    return [line]


def edit_lines[ResultT: ResultModel](definition: RoleDefinition[ResultT]) -> list[str]:
    if not definition.acceptance_test_files:
        return []
    tools = " and ".join(f"`{tool}`" for tool in EDIT_TOOLS.split("|"))
    files = code_list(definition.acceptance_test_files)
    line = (
        "- Edits: when the run has acceptance test files, a PreToolUse hook refuses"
        f" each {tools} call on them that changes a line that isn't a comment line:"
        f" {files}."
    )
    return [line]


def code_list(items: Iterable[str]) -> str:
    return ", ".join(f"`{item}`" for item in items)


def main() -> None:
    for file_name, text in role_views().items():
        (VIEWS_FOLDER / file_name).write_text(text, encoding="utf-8")
