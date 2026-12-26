import re
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, EffortLevel
from pydantic import BaseModel, ConfigDict

from software_factory.config import factory_config
from software_factory.roles.edit_approvals import edit_approvals
from software_factory.roles.edit_guard import edit_guard_hooks
from software_factory.roles.shell_limit import shell_limit_hooks
from software_factory.roles.workflow_tool import workflow_servers

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from claude_agent_sdk import HookMatcher
    from claude_agent_sdk.types import HookEvent

    from software_factory.roles.workflow_tool import WorkflowTool

OPUS = "claude-opus-5-6"

# The standards plugin in the SFE (AD-14).
STANDARDS_PLUGIN = Path("/factory/plugins/standards")
STANDARDS_SKILL = "software-factory-standards:standards"
CHECK_DOCS_SCRIPT = STANDARDS_PLUGIN / "skills" / "standards" / "check_docs.py"

# Meets TD-732-1. `gh` isn't one of them (TR-732-1).
DENIED_COMMANDS = ("Bash(git push:*)", "Bash(git commit:*)")

# The factory standards tell whoever follows them to copy a checklist into their task
# list. The Claude Code the Agent SDK comes with has no `TodoWrite`, so these are its
# task-list tools.
TASK_LIST_TOOLS = ("TaskCreate", "TaskUpdate", "TaskList", "TaskGet")

ROLE_ENVIRONMENT = {
    # Empty, so the role's shell finds no GitHub token in its environment (AD-7,
    # TR-732-1).
    "GH_TOKEN": "",
    "GITHUB_TOKEN": "",
    # Otherwise Claude Code puts its memory in the system prompt, and a role may read
    # only what TR-21 or TR-22 lists.
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    # Leaves a role only the agents its definition gives it. No role's task needs
    # Claude Code's own agents, such as `general-purpose`, which can edit files.
    "CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS": "1",
    # Otherwise a role that starts an agent in the background can hand back its result
    # before the agent answers. Agents started in one message still run at the same
    # time. It also stops a role from running a shell command in the background, which
    # no role's task needs (TR-36).
    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",
}

# The values Claude Code takes for `CLAUDE_CODE_PROMPT_CACHE_TTL`.
type PromptCacheTtl = Literal["5m", "1h"]


class ResultModel(BaseModel):
    """A role's result schema (TD-10).

    Strict, so the check refuses what the JSON Schema the role gets refuses, such as a
    line number given as text.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


def never_aborts_job(_: BaseModel) -> str | None:
    return None


def ignore_result(_: BaseModel) -> None:
    return None


@dataclass(frozen=True)
class RoleDefinition[ResultT: ResultModel]:
    name: str
    model: str
    effort: EffortLevel
    prompt: str
    tools: tuple[str, ...]
    # The permission rules that let it call its tools, such as `Bash(git diff:*)` for a
    # shell that runs only `git diff`. The standards skill's rule and the task-list
    # tools are added to them.
    allowed_rules: tuple[str, ...]
    turn_budget: int
    result_model: type[ResultT]
    # How long Claude Code keeps the session's prompt cache (TD-410-1). It has no
    # default, so every role sets it, and none takes Claude Code's own.
    prompt_cache_ttl: PromptCacheTtl
    # The agents the role may start, by the name it starts each one by. The role also
    # needs `Agent` in `tools`, and each agent's `Agent(<name>)` rule in
    # `allowed_rules`.
    agents: Mapping[str, AgentDefinition] = field(default_factory=dict)
    # Why a result that fits the schema still aborts the role's job, or None when it
    # doesn't.
    aborts_job: Callable[[ResultT], str | None] = never_aborts_job
    # Called with each result the role hands back that fits the schema, even one whose
    # job then aborts.
    handed_back: Callable[[ResultT], object] = ignore_result
    # The run's acceptance test files, as paths from the role's `cwd`, which the edit
    # guard refuses the role's edits to.
    acceptance_test_files: tuple[str, ...] = ()
    # The tools the workflow defines for the role. The role may call each one with no
    # rule for it in `allowed_rules`.
    workflow_tools: tuple[WorkflowTool, ...] = ()
    # The permission rules that refuse calls `allowed_rules` would allow. Every role's
    # `DENIED_COMMANDS` are added to them.
    denied_rules: tuple[str, ...] = ()
    # Whether the role can edit the files in its `cwd` that Claude Code refuses to let
    # the permission rules allow, such as `lefthook.yml`, apart from those in its
    # `.git`.
    edits_every_file: bool = False

    @property
    def turn_cap(self) -> int:
        """Meets FR-528-1."""
        return self.turn_budget * 3 // 2


TOP_COMMENT = re.compile(r"\A<!--.*?-->\n+", re.DOTALL)


def read_prompt(file_name: str) -> str:
    """The prompt file's text, without the comment at its top, if it has one.

    Meets TR-464-1.
    """
    prompt = files("software_factory") / "prompts" / file_name
    return TOP_COMMENT.sub("", prompt.read_text(encoding="utf-8"), count=1)


def role_options[ResultT: ResultModel](
    definition: RoleDefinition[ResultT],
    cwd: Path,
    session_id: str | None,
) -> ClaudeAgentOptions:
    """The options a role starts with, or resumes with when `session_id` is given."""
    claude_code = factory_config().claude_code
    return ClaudeAgentOptions(
        model=definition.model,
        effort=definition.effort,
        # Opus leaves the text of each thinking block out unless it's asked for. Without
        # it, a transcript shows what a role ran but not why, such as what a reviewer
        # suspected before a command settled it.
        thinking={"type": "adaptive", "display": "summarized"},
        # Meets AD-13.
        system_prompt={
            "type": "preset",
            "preset": "claude_code",
            "append": definition.prompt,
        },
        # Skill loads the factory standards, which every role reads for its task.
        tools=[*definition.tools, "Skill", *TASK_LIST_TOOLS],
        # Skill(...) lets it load only the standards skill.
        allowed_tools=[
            *definition.allowed_rules,
            f"Skill({STANDARDS_SKILL})",
            *TASK_LIST_TOOLS,
            *(tool.permission_rule for tool in definition.workflow_tools),
        ],
        mcp_servers=workflow_servers(definition.workflow_tools),
        disallowed_tools=[*DENIED_COMMANDS, *definition.denied_rules],
        # No one is there to answer when Claude Code would ask about a call. It asks
        # about one the rules above don't allow, and about an edit of a path on its own
        # protected list, even when the rules allow it. `dontAsk` refuses both, and
        # `default` asks the callback.
        permission_mode="default" if definition.edits_every_file else "dontAsk",
        can_use_tool=edit_approvals(cwd) if definition.edits_every_file else None,
        hooks=role_hooks(definition, cwd),
        # No settings file and no CLAUDE.md, the project's or any other (AD-13).
        setting_sources=[],
        # Meets AD-14 and AD-432-1. Only the standards skill, since any other skill
        # would give the role instructions that aren't the factory's (AD-13).
        plugins=[{"type": "local", "path": str(STANDARDS_PLUGIN)}],
        skills=[STANDARDS_SKILL],
        env={
            **ROLE_ENVIRONMENT,
            "CLAUDE_CODE_PROMPT_CACHE_TTL": definition.prompt_cache_ttl,
            # Meets TR-806-1.
            "CLAUDE_CODE_AUTO_COMPACT_WINDOW": str(
                claude_code.compaction_window_tokens
            ),
        },
        # The prompt holds text from GitHub, such as the issue's body. Without this, an
        # @path in it makes Claude Code read that file into the prompt (TR-21, TR-22).
        verbatim_prompts=True,
        agents=dict(definition.agents) or None,
        # Meets FR-528-1. Claude Code counts only the role's own turns against
        # `max_turns`, and a call to an agent the role starts is one of them.
        max_turns=definition.turn_cap,
        # The role hands back its result as the Agent SDK's structured output, the SDK's
        # own way to get a result in a set shape, so the workflow builds nothing of its
        # own to get one (TR-1). The schema is generated from the role's Pydantic model,
        # so the schema the role gets and the check the workflow runs can't drift apart.
        output_format={
            "type": "json_schema",
            "schema": definition.result_model.model_json_schema(),
        },
        cwd=cwd,
        resume=session_id,
        # Meets TR-741-1.
        max_buffer_size=claude_code.message_limit_bytes,
    )


def role_hooks[ResultT: ResultModel](
    definition: RoleDefinition[ResultT], cwd: Path
) -> dict[HookEvent, list[HookMatcher]] | None:
    """The hooks a role starts with, or None when it has none."""
    hooks: dict[HookEvent, list[HookMatcher]] = {}
    for role_hook in (
        shell_limit_hooks(definition.tools, definition.allowed_rules),
        edit_guard_hooks(definition.acceptance_test_files, cwd),
    ):
        for event, matchers in (role_hook or {}).items():
            hooks.setdefault(event, []).extend(matchers)
    return hooks or None
