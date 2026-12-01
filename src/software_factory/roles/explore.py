from claude_agent_sdk import AgentDefinition

from software_factory.roles.definition import OPUS, read_prompt

# The name a role starts it by, in the Agent tool's call and in the role's
# `Agent(explore)` rule.
EXPLORE = "explore"

# Meets TD-35.
EXPLORE_AGENT = AgentDefinition(
    # Claude Code shows it to the role in the Agent tool's description, so the role
    # knows what the agent is for.
    description=(
        "Searches the repo, and hands back where things are, with file paths and line"
        " numbers. It can't change a file or run a command."
    ),
    prompt=read_prompt("explore.md"),
    # Read, Glob and Grep search and read the working copy. Without a shell, it
    # can't change a file or run a command, whatever its prompt says.
    tools=["Read", "Glob", "Grep"],
    # Meets AD-19.
    model=OPUS,
)
