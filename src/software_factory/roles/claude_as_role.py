"""How a role's Claude Code runs as the role's user, and keeps the session's transcript
in the run folder."""

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

import claude_agent_sdk

from software_factory.role_users import CLAUDE_AS_ROLE
from software_factory.roles.transcripts import (
    TranscriptError,
    claude_config_folder,
    copy_tool_results,
)

if TYPE_CHECKING:
    from claude_agent_sdk import ClaudeAgentOptions

    from software_factory.role_users import RoleUser
    from software_factory.roles.transcripts import TranscriptStore

# The Claude Code that comes with the Agent SDK, which the SDK runs when it's given no
# other.
CLAUDE_CODE = Path(claude_agent_sdk.__file__).parent / "_bundled" / "claude"


def as_role_user(
    options: ClaudeAgentOptions, user: RoleUser, store: TranscriptStore
) -> ClaudeAgentOptions:
    """The options, with Claude Code started as the role's user, and its transcript
    written into the run folder as Claude Code writes it (FR-40).

    The Agent SDK's own `user` option isn't used. It needs the workflow to run as root,
    it leaves the role in root's group, and it hands the role the workflow's whole
    environment.
    """
    return replace(
        options,
        cli_path=CLAUDE_AS_ROLE,
        env={
            **options.env,
            # What CLAUDE_AS_ROLE starts.
            "FACTORY_ROLE_USER": user.name,
            "FACTORY_CLAUDE_CODE": str(CLAUDE_CODE),
            # Where the role's Claude Code writes its sessions, which is where the
            # Agent SDK looks for the transcript lines it hands to the store.
            "CLAUDE_CONFIG_DIR": str(claude_config_folder(user)),
        },
        session_store=store,
        # Each line as Claude Code writes it, not once a turn, so a run that stops
        # partway leaves each step it took.
        session_store_flush="eager",
    )


async def kept_transcript(
    store: TranscriptStore, user: RoleUser, mirror_errors: list[str]
) -> TranscriptError | None:
    """Copies the session's tool results into the run folder, when every line of its
    transcript reached it. Hands back why the session's transcript isn't all in the run
    folder, or None when it is."""
    if mirror_errors:
        message = (
            "Lines of a role's transcript couldn't be written to the run folder:"
            f" {'; '.join(mirror_errors)}"
        )
        return TranscriptError(message)
    try:
        await copy_tool_results(store, user)
    except TranscriptError as error:
        return error
    return None
