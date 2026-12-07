import asyncio
import uuid
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

import claude_agent_sdk
from claude_agent_sdk import (
    ClaudeAgentOptions,
    Message,
)

from software_factory.role_users import CLAUDE_AS_ROLE
from software_factory.roles.agent_list import (
    AgentListEntry,
    add_entry,
    model_uses,
    stopped_entry,
)
from software_factory.roles.definition import ResultModel, RoleDefinition, role_options
from software_factory.roles.role_result import (
    RoleFailedError,
    Streamed,
    ended_with_result,
    error_text,
    fitting_result,
    raise_tool_failure,
    read_result,
    usage_limit_reached,
)
from software_factory.roles.transcripts import (
    TRANSCRIPTS,
    TranscriptError,
    TranscriptStore,
    claude_config_folder,
    copy_tool_results,
)
from software_factory.roles.usage_limit import with_limit

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from software_factory.role_users import RoleUser

# The Claude Code that comes with the Agent SDK, which the SDK runs when it's given no
# other.
CLAUDE_CODE = Path(claude_agent_sdk.__file__).parent / "_bundled" / "claude"


class Query(Protocol):
    """The Agent SDK's `query`, or a fake of it in tests."""

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]: ...


class NewSessions(Protocol):
    def started(self, role: str, session_id: str, cwd: Path) -> None:
        """Called as the role `role` starts a new session in `cwd`, before the role
        gets its prompt."""


@dataclass(frozen=True)
class RoleOutcome[ResultT: ResultModel]:
    result: ResultT
    session_id: str
    # The user the session ran as, which it resumes as too, since only that user can
    # read the session (TD-3).
    user: RoleUser


@dataclass(frozen=True)
class RoleCall[ResultT: ResultModel]:
    """One time the workflow starts or resumes a role."""

    definition: RoleDefinition[ResultT]
    prompt: str
    user: RoleUser
    resumed: bool


class RoleRunner:
    def __init__(
        self,
        query: Query,
        agent_list: Path | None = None,
        transcripts: Path = TRANSCRIPTS,
        new_sessions: NewSessions | None = None,
    ) -> None:
        """`agent_list` is the run folder's list of roles, or None to keep no list.
        `transcripts` is the run folder's folder of transcripts. `new_sessions` is told
        of each new session the runner starts, or None when nothing is told.
        """
        self._query = query
        self._agent_list = agent_list
        self._transcripts = transcripts
        self._new_sessions = new_sessions
        # Each start or resume this runner made, and each one made by a runner that
        # `telling` made from it or that made it, as the list in the run folder gives
        # it, whether or not the runner keeps that list.
        self.starts: list[AgentListEntry] = []

    def telling(self, new_sessions: NewSessions) -> RoleRunner:
        """A runner that tells `new_sessions` of each new session it starts, and keeps
        its starts in this runner's `starts`."""
        runner = RoleRunner(
            self._query, self._agent_list, self._transcripts, new_sessions
        )
        runner.starts = self.starts
        return runner

    async def start[ResultT: ResultModel](
        self,
        definition: RoleDefinition[ResultT],
        prompt: str,
        cwd: Path,
        user: RoleUser,
    ) -> RoleOutcome[ResultT]:
        """Starts the role in `cwd`, as the role's user `user` (TD-32), in a new
        session whose ID the runner picks."""
        session_id = str(uuid.uuid4())
        options = replace(
            role_options(definition, cwd, session_id=None), session_id=session_id
        )
        if self._new_sessions is not None:
            self._new_sessions.started(definition.name, session_id, cwd)
        call = RoleCall(definition, prompt, user, resumed=False)
        return await self._run(call, options)

    async def resume[ResultT: ResultModel](
        self,
        outcome: RoleOutcome[ResultT],
        definition: RoleDefinition[ResultT],
        prompt: str,
        cwd: Path,
    ) -> RoleOutcome[ResultT]:
        """Resumes the role's session in `cwd`, as the user it started as."""
        options = role_options(definition, cwd, session_id=outcome.session_id)
        call = RoleCall(definition, prompt, outcome.user, resumed=True)
        return await self._run(call, options)

    async def _run[ResultT: ResultModel](
        self, call: RoleCall[ResultT], options: ClaudeAgentOptions
    ) -> RoleOutcome[ResultT]:
        store = TranscriptStore(self._transcripts)
        options = as_role_user(options, call.user, store)
        streamed = Streamed()
        name = call.definition.name
        turn_budget = call.definition.turn_budget
        try:
            await streamed.read(self._query(prompt=call.prompt, options=options))
        except asyncio.CancelledError:
            # The workflow stopped the role, and the list still shows it ran (FR-46).
            # A role that already sent its result gets the entry its result gives,
            # since the stop came only while the SDK was closing the session.
            self._add_start(
                stopped_entry(
                    name,
                    resumed=call.resumed,
                    replies=len(streamed.reply_ids),
                    turn_budget=turn_budget,
                )
                if streamed.result_message is None
                else agent_list_entry(call, streamed)
            )
            # A stopped session's long tool outputs are kept too. Why they couldn't be
            # kept doesn't replace the stop.
            await kept_transcript(store, call.user, streamed.mirror_errors)
            raise
        self._add_start(agent_list_entry(call, streamed))
        # Raised only after the role's own reasons are checked, which say more about
        # why its job ends.
        transcript_error = await kept_transcript(
            store, call.user, streamed.mirror_errors
        )
        # Ahead of the checks below, so a result whose job aborts is handed on too.
        handed_back = fitting_result(call.definition, streamed)
        if handed_back is not None:
            call.definition.handed_back(handed_back)
        try:
            # Raised ahead of the role's own reasons, since a role whose tool failed
            # may still hand back a result, or stop because of the failure.
            raise_tool_failure(call.definition)
            result_message = ended_with_result(name, streamed)
            result = read_result(call.definition, result_message)
        except RoleFailedError as error:
            limit = usage_limit_reached(streamed)
            if limit is None:
                raise
            # Meets FR-381-11.
            raise RoleFailedError(with_limit(str(error), limit), limit) from error
        if transcript_error is not None:
            raise transcript_error
        return RoleOutcome(
            result=result, session_id=result_message.session_id, user=call.user
        )

    def _add_start(self, entry: AgentListEntry) -> None:
        self.starts.append(entry)
        if self._agent_list is not None:
            add_entry(self._agent_list, entry)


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


def agent_list_entry[ResultT: ResultModel](
    call: RoleCall[ResultT], streamed: Streamed
) -> AgentListEntry:
    agent = call.definition.name
    result_message = streamed.result_message
    replies = len(streamed.reply_ids)
    if result_message is None:
        sdk_error = streamed.sdk_error
        return AgentListEntry(
            agent=agent,
            resumed=call.resumed,
            session_id=None,
            ended="no_result",
            error=None if sdk_error is None else str(sdk_error),
            turns=None,
            replies=replies,
            turn_budget=call.definition.turn_budget,
            cost_usd=None,
            models=None,
            duration_ms=None,
            result=None,
        )
    failed = result_message.is_error or result_message.subtype != "success"
    return AgentListEntry(
        agent=agent,
        resumed=call.resumed,
        session_id=result_message.session_id,
        ended=result_message.subtype,
        error=error_text(result_message) if failed else None,
        turns=result_message.num_turns,
        replies=replies,
        turn_budget=call.definition.turn_budget,
        cost_usd=result_message.total_cost_usd,
        models=model_uses(result_message.model_usage),
        duration_ms=result_message.duration_ms,
        result=result_message.structured_output,
    )
