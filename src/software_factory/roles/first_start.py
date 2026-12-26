"""The implementer's first start in the run folder's list of agents, which the context
budget is for (FR-806-3)."""

from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.roles.agent_list import AgentListEntry
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.role_result import Streamed
from software_factory.roles.transcripts import replies_made

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.roles.definition import ResultModel, RoleDefinition


def with_context_budget(
    entry: AgentListEntry, starts: Sequence[AgentListEntry]
) -> AgentListEntry:
    """The entry, with the context budget when it's the implementer's first start.
    `starts` is each entry before it."""
    if (
        entry.agent != IMPLEMENTER.name
        or entry.resumed
        or entry.fix_request is not None
        or has_first_start(starts)
    ):
        return entry
    budget = factory_config().implementer.context_budget_tokens
    return entry.model_copy(update={"context_budget": budget})


def has_first_start(starts: Sequence[AgentListEntry]) -> bool:
    # A start that used no context did none of the work, such as one whose Claude Code
    # failed to start, so the next one can still be the first.
    return any(
        start.context_budget is not None and start.context_used is not None
        for start in starts
    )


def cut_off_first_start[ResultT: ResultModel](
    definition: RoleDefinition[ResultT],
    session_id: str,
    transcript: str,
    starts: Sequence[AgentListEntry],
) -> AgentListEntry | None:
    """The entry of the implementer's first start, by its session's transcript, when a
    machine stop kept it out of the list. None when `starts` has it, when the role isn't
    the implementer, or when the transcript gives no context it used."""
    if definition.name != IMPLEMENTER.name or has_first_start(starts):
        return None
    made = Streamed()
    for message_id, usage in replies_made(transcript):
        made.add_reply(message_id, usage)
    if made.context_used is None:
        return None
    return AgentListEntry(
        agent=definition.name,
        resumed=False,
        session_id=session_id,
        ended="cut_off",
        error=None,
        turns=None,
        replies=len(made.reply_ids),
        turn_budget=definition.turn_budget,
        context_used=made.context_used,
        cost_usd=None,
        models=None,
        duration_ms=None,
        result=None,
    )
