import asyncio
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

import claude_agent_sdk
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKError,
    Message,
    MirrorErrorMessage,
    RateLimitEvent,
    ResultMessage,
)
from pydantic import ValidationError

from software_factory.role_users import CLAUDE_AS_ROLE
from software_factory.roles.agent_list import (
    AgentListEntry,
    add_entry,
    agent_list_entry,
    error_text,
    stopped_entry,
)
from software_factory.roles.definition import ResultModel, RoleDefinition, role_options
from software_factory.roles.transcripts import (
    TRANSCRIPTS,
    TranscriptError,
    TranscriptStore,
    claude_config_folder,
    copy_tool_results,
)
from software_factory.roles.usage_limit import UsageLimit, limit_sentence, reached_limit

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


class RoleFailedError(Exception):
    """A role's result, or the lack of one, aborts its job (TR-30, FR-81).

    The message says why, in words for the owner. `usage_limit` is the usage limit the
    role's session ended on, or None when it didn't end on one.
    """

    def __init__(self, message: str, *, usage_limit: UsageLimit | None = None) -> None:
        super().__init__(message)
        self.usage_limit = usage_limit


@dataclass(frozen=True)
class RoleOutcome[ResultT: ResultModel]:
    result: ResultT
    session_id: str
    # The user the session ran as, which it resumes as too, since only that user can
    # read the session (TD-3).
    user: RoleUser


@dataclass(frozen=True)
class NewSession:
    """Where a role starts a new session."""

    cwd: Path
    user: RoleUser
    # The session's ID, or None to let Claude Code pick one.
    session_id: str | None = None


@dataclass(frozen=True)
class RoleCall[ResultT: ResultModel]:
    """One time the workflow starts or resumes a role."""

    definition: RoleDefinition[ResultT]
    prompt: str
    user: RoleUser
    resumed: bool


@dataclass
class Streamed:
    """What a role's session sent, read to its end. The Agent SDK hands the session
    store the transcript's lines until then, which can be after the result, such as
    while a subagent runs in the background."""

    result_message: ResultMessage | None = None
    sdk_error: ClaudeSDKError | None = None
    # Why lines of the session's transcript couldn't be written to the run folder.
    mirror_errors: list[str] = field(default_factory=list)
    # The ID of each reply the role's model made, outside any subagent.
    reply_ids: set[str] = field(default_factory=set)
    # The usage limit the session's last rate limit event says it reached, or None.
    # The last event counts, since a later event says the limit's state changed.
    usage_limit: UsageLimit | None = None

    async def read(self, messages: AsyncIterator[Message]) -> None:
        try:
            async for message in messages:
                if isinstance(message, ResultMessage):
                    self.result_message = message
                elif isinstance(message, RateLimitEvent):
                    self.usage_limit = reached_limit(message)
                elif isinstance(message, MirrorErrorMessage):
                    self.mirror_errors.append(message.error)
                elif (
                    isinstance(message, AssistantMessage)
                    and message.parent_tool_use_id is None
                    and message.message_id is not None
                ):
                    self.reply_ids.add(message.message_id)
        except ClaudeSDKError as error:
            self.sdk_error = error


class RoleRunner:
    def __init__(
        self,
        query: Query,
        agent_list: Path | None = None,
        transcripts: Path = TRANSCRIPTS,
    ) -> None:
        """`agent_list` is the run folder's list of roles, or None to keep no list.
        `transcripts` is the run folder's folder of transcripts.
        """
        self._query = query
        self._agent_list = agent_list
        self._transcripts = transcripts
        # Each start or resume this runner made, as the list in the run folder gives
        # it, whether or not the runner keeps that list.
        self.starts: list[AgentListEntry] = []

    async def start[ResultT: ResultModel](
        self,
        definition: RoleDefinition[ResultT],
        prompt: str,
        cwd: Path,
        user: RoleUser,
    ) -> RoleOutcome[ResultT]:
        """Starts the role in `cwd`, as the role's user `user` (TD-32)."""
        return await self.start_session(definition, prompt, NewSession(cwd, user))

    async def start_session[ResultT: ResultModel](
        self, definition: RoleDefinition[ResultT], prompt: str, session: NewSession
    ) -> RoleOutcome[ResultT]:
        """Starts the role in a new session, as the role's user (TD-32)."""
        options = role_options(definition, session.cwd, session_id=session.session_id)
        call = RoleCall(definition, prompt, session.user, resumed=False)
        return await self._run(call, options)

    async def resume[ResultT: ResultModel](
        self,
        outcome: RoleOutcome[ResultT],
        definition: RoleDefinition[ResultT],
        prompt: str,
        cwd: Path,
    ) -> RoleOutcome[ResultT]:
        """Resumes the role's session in `cwd`, as the user it started as."""
        options = role_options(definition, cwd, resume=outcome.session_id)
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
        # Raised ahead of the role's own reasons, since a role whose tool failed may
        # still hand back a result, or stop because of the failure.
        raise_tool_failure(call.definition)
        try:
            result_message = ended_with_result(name, streamed)
            result = read_result(call.definition, result_message)
        except RoleFailedError as error:
            limit = streamed.usage_limit
            if limit is None or not ended_with_error(streamed):
                raise
            # Meets FR-381-11.
            message = f"{error} {limit_sentence(limit)}"
            raise RoleFailedError(message, usage_limit=limit) from error
        if transcript_error is not None:
            raise transcript_error
        return RoleOutcome(
            result=result, session_id=result_message.session_id, user=call.user
        )

    def _add_start(self, entry: AgentListEntry) -> None:
        self.starts.append(entry)
        if self._agent_list is not None:
            add_entry(self._agent_list, entry)


def raise_tool_failure[ResultT: ResultModel](
    definition: RoleDefinition[ResultT],
) -> None:
    """Raises RoleFailedError when a call to a tool the workflow defines failed."""
    for tool in definition.workflow_tools:
        if tool.failures:
            error = tool.failures[0]
            message = f"The {definition.name}'s tool {tool.name} failed: {error}"
            raise RoleFailedError(message) from error


def ended_with_result(name: str, streamed: Streamed) -> ResultMessage:
    """The result message of the role, or of the skill run's session, that `name`
    names. Raises RoleFailedError when it sent none."""
    result_message = streamed.result_message
    sdk_error = streamed.sdk_error
    # When a role ends with an error result, such as at its turn cap, the SDK hands
    # over the result message and then raises. The result message says more than the
    # error does.
    if sdk_error is not None and (
        result_message is None or not result_message.is_error
    ):
        reason = f"The {name} stopped with an error: {sdk_error}"
        raise RoleFailedError(reason) from sdk_error
    if result_message is None:
        reason = f"The {name} ended without a result."
        raise RoleFailedError(reason)
    return result_message


def ended_with_error(streamed: Streamed) -> bool:
    """Whether the session ended with an error, other than at its turn cap."""
    result_message = streamed.result_message
    if result_message is None:
        return True
    if result_message.subtype == "error_max_turns":
        return False
    return (
        streamed.sdk_error is not None
        or result_message.is_error
        or result_message.subtype != "success"
    )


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


def fitting_result[ResultT: ResultModel](
    definition: RoleDefinition[ResultT], streamed: Streamed
) -> ResultT | None:
    """The result the role handed back, or None when it handed back none that fits
    its result schema. A result whose job aborts counts too."""
    try:
        result_message = ended_with_result(definition.name, streamed)
        return schema_result(definition, result_message)
    except RoleFailedError:
        return None


def read_result[ResultT: ResultModel](
    definition: RoleDefinition[ResultT], result_message: ResultMessage
) -> ResultT:
    """Checks the role's result against its result schema (TR-1), then whether it
    aborts the role's job."""
    result = schema_result(definition, result_message)
    reason = definition.aborts_job(result)
    if reason is not None:
        raise RoleFailedError(reason)
    return result


def schema_result[ResultT: ResultModel](
    definition: RoleDefinition[ResultT], result_message: ResultMessage
) -> ResultT:
    """The role's result, checked against its result schema (TR-1)."""
    name = definition.name
    if result_message.subtype == "error_max_turns":
        # Meets FR-81.
        message = f"The {name} reached its turn cap of {definition.turn_cap} turns."
        raise RoleFailedError(message)
    if result_message.is_error or result_message.subtype != "success":
        message = f"The {name} stopped with an error: {error_text(result_message)}"
        raise RoleFailedError(message)
    # The SDK reports success with no structured output when the role ends without
    # ever making a valid structured-output call. It nudges the role once to make
    # one, and the role can ignore the nudge. So success alone isn't a result.
    if result_message.structured_output is None:
        message = f"The {name} ended without handing back a result."
        raise RoleFailedError(message)
    try:
        return definition.result_model.model_validate(result_message.structured_output)
    except ValidationError as error:
        message = f"The {name}'s result doesn't fit its result schema: {error}"
        raise RoleFailedError(message) from error
