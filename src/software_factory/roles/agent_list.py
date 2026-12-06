"""The run folder's list of each time the workflow started or resumed a role (FR-46)."""

from typing import TYPE_CHECKING

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    TypeAdapter,
    ValidationError,
)

if TYPE_CHECKING:
    from pathlib import Path

    from claude_agent_sdk import ResultMessage

    from software_factory.roles.definition import ResultModel
    from software_factory.roles.run import RoleCall, Streamed


class ModelUse(BaseModel):
    """One model's use in a role's session by the end of one start or resume (FR-46).

    Read from the `modelUsage` in Claude Code's result by its camelCase names, and that
    object holds more keys than these. Written to the list, and read back, by the names
    here.
    """

    model_config = ConfigDict(
        frozen=True, validate_by_alias=True, validate_by_name=True
    )

    input_tokens: int = Field(alias="inputTokens")
    output_tokens: int = Field(alias="outputTokens")
    cache_read_input_tokens: int = Field(alias="cacheReadInputTokens")
    cache_creation_input_tokens: int = Field(alias="cacheCreationInputTokens")
    web_search_requests: int = Field(alias="webSearchRequests")
    cost_usd: float = Field(alias="costUSD")


MODEL_USES = TypeAdapter(dict[str, ModelUse])


class AgentListEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    agent: str
    resumed: bool
    # The transcript is `<session_id>.jsonl`, in the run folder's transcripts. None when
    # the role stopped before Claude Code sent its result.
    session_id: str | None
    # The result's subtype, such as `success` or `error_max_turns`, or `no_result`, or
    # `stopped_by_workflow` when the workflow stopped the role before Claude Code sent
    # its result.
    ended: str
    error: str | None
    # Claude Code's `num_turns`, which isn't what the turn cap counts. A start can take
    # more of them than its cap and still end with its result.
    turns: int | None
    # The replies the role's model made in this start or resume, outside any subagent,
    # which are what its turn cap counts. None in a line written without it.
    replies: int | None = None
    # Meets FR-528-4. None in a line written without it.
    turn_budget: int | None = None
    # Claude Code gives a resumed session's cost and tokens as the session's totals so
    # far, not the resume's own, so each line's `cost_usd` and `models` include the
    # lines before it for the same session.
    cost_usd: float | None
    # Each model the role used, by the model's name. None when there's no result, when
    # the result's `modelUsage` doesn't fit `ModelUse`, or in a line without the field.
    models: dict[str, ModelUse] | None = None
    duration_ms: int | None
    result: JsonValue

    def past_turn_budget(self) -> bool:
        # Replies, not `turns`, since a turn is one reply from the role's model.
        if self.replies is None or self.turn_budget is None:
            return False
        return self.replies > self.turn_budget


def model_uses(model_usage: object) -> dict[str, ModelUse] | None:
    """The `modelUsage` in Claude Code's result, checked against `ModelUse` (TR-14).

    None when it doesn't fit, since a token count that's missing doesn't change the
    run's work, so it doesn't end the run.
    """
    try:
        return MODEL_USES.validate_python(model_usage)
    except ValidationError:
        return None


def add_entry(agent_list: Path, entry: AgentListEntry) -> None:
    """Adds the entry to the end of the list, one JSON object a line.

    Each start or resume gets its line as it ends, so a run that stops partway keeps the
    lines written before it.
    """
    with agent_list.open("a", encoding="utf-8") as file:
        file.write(entry.model_dump_json() + "\n")


def stopped_entry(
    agent: str, *, resumed: bool, replies: int, turn_budget: int
) -> AgentListEntry:
    return AgentListEntry(
        agent=agent,
        resumed=resumed,
        session_id=None,
        ended="stopped_by_workflow",
        error=None,
        turns=None,
        replies=replies,
        turn_budget=turn_budget,
        cost_usd=None,
        models=None,
        duration_ms=None,
        result=None,
    )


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


def error_text(result_message: ResultMessage) -> str:
    if result_message.errors:
        return "; ".join(result_message.errors)
    # An API failure arrives with the subtype "success", no errors, and the text in
    # the result.
    if result_message.result and result_message.result.strip():
        return result_message.result.strip()
    return result_message.subtype
