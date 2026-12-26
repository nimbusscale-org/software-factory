import asyncio
import uuid
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Protocol

from software_factory.roles.agent_list import (
    AgentListEntry,
    add_entry,
    model_uses,
    stopped_entry,
)
from software_factory.roles.as_role_user import as_role_user
from software_factory.roles.copy_notice import made_again, new_copy
from software_factory.roles.definition import ResultModel, RoleDefinition, role_options
from software_factory.roles.first_start import cut_off_first_start, with_context_budget
from software_factory.roles.implementer import IMPLEMENTER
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
    kept_transcript,
    messages_given,
    put_back_session,
    transcripts_of,
)
from software_factory.roles.usage_limit import with_limit

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import (
        ClaudeAgentOptions,
        Message,
    )

    from software_factory.role_users import RoleUser

# Meets TR-381-4.
RESUMED_RUN_NOTICE = (
    "Your work stopped partway, and goes on now in a new SFE. Only the files in your"
    " copy were kept, at the same path. Anything else your work left in the SFE that"
    " stopped is gone, such as a file outside your copy or a process you started."
)
# Meets TR-524-3.
CARRY_ON = "Carry on with your task from where it stopped, and hand back your result."


class Query(Protocol):
    """The Agent SDK's `query`, or a fake of it in tests."""

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]: ...


class NewSessions(Protocol):
    @property
    def fix_request(self) -> str | None:
        """The ID of the fix request the roles work on, or None for the issue's
        work."""

    def started(self, role: str, session_id: str, cwd: Path) -> None:
        """Called as the role `role` starts a session in `cwd`, or resumes one for a new
        job, before the role gets its prompt."""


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
        of each job the runner starts, in a new session or a resumed one, and names the
        fix request that each start and resume is for. It's None when nothing is told.
        """
        self._query = query
        self._agent_list = agent_list
        self._transcripts = transcripts
        self._new_sessions = new_sessions
        # Each start or resume this runner made, and each one made by a runner that
        # `telling` made from it or that made it, as the list in the run folder gives
        # it, whether or not the runner keeps that list.
        self.starts: list[AgentListEntry] = []
        # The ID of each session that this runner, or one that `telling` made from it or
        # that made it, started or resumed. `resume` takes a session not among them for
        # one from another SFE.
        self._sessions_here: set[str] = set()
        # The ID of the fix request the implementer's copy was made again for
        # (TD-744-2), or None when it's the copy the run started with.
        self.copy_made_for: str | None = None

    def telling(self, new_sessions: NewSessions) -> RoleRunner:
        """A runner that tells `new_sessions` of each job it starts, and keeps its
        starts and its sessions with this runner's."""
        runner = RoleRunner(
            self._query, self._agent_list, self._transcripts, new_sessions
        )
        runner.starts = self.starts
        runner._sessions_here = self._sessions_here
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
        # Picked here, not read from the role's result, so `new_sessions` is told of it
        # before the role starts. A role that stops before its result hands back no
        # session ID, and a resumed run still carries on its session (TD-381-3).
        session_id = str(uuid.uuid4())
        options = replace(
            role_options(definition, cwd, session_id=None), session_id=session_id
        )
        if self._new_sessions is not None:
            self._new_sessions.started(definition.name, session_id, cwd)
        self._sessions_here.add(session_id)
        call = RoleCall(definition, prompt, user, resumed=False)
        return await self._run(call, options)

    async def resume[ResultT: ResultModel](
        self,
        outcome: RoleOutcome[ResultT],
        definition: RoleDefinition[ResultT],
        prompt: str,
        cwd: Path,
    ) -> RoleOutcome[ResultT]:
        """Resumes the role's session in `cwd` for a new job, as the user it started as.

        A session from another SFE is first put back from its files in the run folder
        (TD-381-3), when the run folder holds them.
        """
        session_id = outcome.session_id
        if session_id not in self._sessions_here:
            transcript = await put_back_session(
                self._transcripts, session_id, outcome.user
            )
            if transcript is not None:
                # Meets TR-381-4 and TR-524-4.
                untold = self._untold_copy(definition.name, transcript)
                notice = RESUMED_RUN_NOTICE if untold is None else new_copy(untold)
                prompt = f"{notice}\n\n{prompt}"
        self._sessions_here.add(session_id)
        if self._new_sessions is not None:
            # Only once the session is put back, so a job that the role can't be given
            # has no start.
            self._new_sessions.started(definition.name, session_id, cwd)
        options = role_options(definition, cwd, session_id=session_id)
        call = RoleCall(definition, prompt, outcome.user, resumed=True)
        return await self._run(call, options)

    async def carry_on[ResultT: ResultModel](
        self,
        definition: RoleDefinition[ResultT],
        prompt: str,
        cwd: Path,
        *session: *tuple[RoleUser, str],
    ) -> RoleOutcome[ResultT]:
        """Resumes, in `cwd`, a session from another SFE whose job didn't finish, from
        its files in the run folder (TD-381-3). `session` is the role's user the session
        ran as, and the session's ID. `prompt` is the job's own message.

        Raises TranscriptError when the run folder holds no transcript of the session.
        """
        user, session_id = session
        transcript = await put_back_session(self._transcripts, session_id, user)
        if transcript is None:
            message = f"The run folder holds no transcript of the session {session_id}."
            raise TranscriptError(message)
        # Meets TR-381-4 and TR-524-3.
        message = carry_on_message(self._untold_copy(definition.name, transcript))
        given_as = forms_of(prompt, self.copy_made_for)
        if given_as.isdisjoint(messages_given(transcript)):
            message = f"{message}\n\n{prompt}"
        self._sessions_here.add(session_id)
        options = role_options(definition, cwd, session_id=session_id)
        call = RoleCall(definition, message, user, resumed=True)
        if self._fix_request() is None:
            cut_off = cut_off_first_start(
                definition, session_id, transcript, self.starts
            )
            if cut_off is not None:
                self._add_start(cut_off)
        return await self._run(call, options)

    def _untold_copy(self, role: str, transcript: str) -> str | None:
        """`copy_made_for`, when the session of the role named `role` still has to be
        told that its copy was made again, or None.

        Goes by the messages in the transcript, since a job that has a start may have
        stopped before its message reached the session.
        """
        copy = self.copy_made_for
        if copy is None or role != IMPLEMENTER.name:
            return None
        text = made_again(copy)
        told = any(text in message for message in messages_given(transcript))
        return None if told else copy

    def has_transcript(self, session_id: str) -> bool:
        """Whether the run folder holds a transcript of the session with a line in
        it."""
        return any(
            path.stat().st_size > 0
            for path in transcripts_of(self._transcripts, session_id)
        )

    async def _run[ResultT: ResultModel](
        self, call: RoleCall[ResultT], options: ClaudeAgentOptions
    ) -> RoleOutcome[ResultT]:
        store = TranscriptStore(self._transcripts)
        options = as_role_user(options, call.user, store)
        streamed = Streamed()
        name = call.definition.name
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
                    turn_budget=call.definition.turn_budget,
                    streamed=streamed,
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
        self._sessions_here.add(result_message.session_id)
        return RoleOutcome(
            result=result, session_id=result_message.session_id, user=call.user
        )

    def _fix_request(self) -> str | None:
        return None if self._new_sessions is None else self._new_sessions.fix_request

    def _add_start(self, entry: AgentListEntry) -> None:
        entry = entry.model_copy(update={"fix_request": self._fix_request()})
        entry = with_context_budget(entry, self.starts)
        self.starts.append(entry)
        if self._agent_list is not None:
            add_entry(self._agent_list, entry)


def carry_on_message(untold_copy: str | None) -> str:
    """Asks an agent to carry on its job in a new SFE. `untold_copy` is the ID of the
    fix request its copy was made again for, when it has to be told so, or None."""
    copy = [] if untold_copy is None else [made_again(untold_copy)]
    return "\n\n".join([RESUMED_RUN_NOTICE, *copy, CARRY_ON])


def forms_of(prompt: str, copy_made_for: str | None) -> set[str]:
    """Each text that gives a session the job's message `prompt`: the message alone, or
    after a notice or the request to carry on."""
    before = [RESUMED_RUN_NOTICE, carry_on_message(None)]
    if copy_made_for is not None:
        before += [new_copy(copy_made_for), carry_on_message(copy_made_for)]
    return {prompt, *(f"{text}\n\n{prompt}" for text in before)}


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
            context_used=streamed.context_used,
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
        context_used=streamed.context_used,
        cost_usd=result_message.total_cost_usd,
        models=model_uses(result_message.model_usage),
        duration_ms=result_message.duration_ms,
        result=result_message.structured_output,
    )
