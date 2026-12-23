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
    holds_message,
    kept_transcript,
    put_back_session,
    transcripts_of,
    whole_lines,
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
# Meets TR-381-4 for an agent whose copy TD-744-2 made again.
COPY_MADE_AGAIN_NOTICE = (
    "Your work stopped, and goes on now in a new SFE. Your copy was made again, at the"
    " same path, from the run branch on GitHub, so only the files on the run branch"
    " were kept. Anything else your work left is gone, such as a change that isn't on"
    " the run branch, a file outside your copy or a process you started. So is each"
    " file git ignores, apart from what the project setup makes."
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
        of each new session the runner starts, and names the fix request that each
        start and resume is for. It's None when nothing is told.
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
        # Whether this resume of the run made again the copy of each session that
        # `resume` puts back from the run folder.
        self.copy_made_again = False

    def telling(self, new_sessions: NewSessions) -> RoleRunner:
        """A runner that tells `new_sessions` of each new session it starts, and keeps
        its starts and its sessions with this runner's."""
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
        """Resumes the role's session in `cwd`, as the user it started as.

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
                notice = (
                    COPY_MADE_AGAIN_NOTICE
                    if self.copy_made_again
                    else RESUMED_RUN_NOTICE
                )
                prompt = f"{notice}\n\n{prompt}"
        self._sessions_here.add(session_id)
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
        message = f"{RESUMED_RUN_NOTICE}\n\n{CARRY_ON}"
        if not holds_message(transcript, given_as(prompt)):
            message = f"{message}\n\n{prompt}"
        self._sessions_here.add(session_id)
        options = role_options(definition, cwd, session_id=session_id)
        call = RoleCall(definition, message, user, resumed=True)
        return await self._run(call, options)

    def has_transcript(self, session_id: str) -> bool:
        """Whether the run folder holds a transcript of the session with a line in
        it."""
        return any(
            path.stat().st_size > 0
            for path in transcripts_of(self._transcripts, session_id)
        )

    def was_given(self, session_id: str, prompt: str) -> bool:
        """Whether a transcript of the session in the run folder holds `prompt` as a
        message the session was given."""
        return any(
            holds_message(
                whole_lines(path.read_bytes()).decode(),
                given_as(prompt),
            )
            for path in transcripts_of(self._transcripts, session_id)
        )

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
        self._sessions_here.add(result_message.session_id)
        return RoleOutcome(
            result=result, session_id=result_message.session_id, user=call.user
        )

    def _add_start(self, entry: AgentListEntry) -> None:
        if self._new_sessions is not None:
            fix_request = self._new_sessions.fix_request
            entry = entry.model_copy(update={"fix_request": fix_request})
        self.starts.append(entry)
        if self._agent_list is not None:
            add_entry(self._agent_list, entry)


def given_as(prompt: str) -> set[str]:
    """Each text a transcript can hold a job's message `prompt` as, since the message
    follows a notice on a resume in a resumed run's SFE."""
    notices = (RESUMED_RUN_NOTICE, COPY_MADE_AGAIN_NOTICE)
    return {prompt, *(f"{notice}\n\n{prompt}" for notice in notices)}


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
