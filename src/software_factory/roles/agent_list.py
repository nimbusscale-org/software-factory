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
    from collections.abc import Iterable
    from pathlib import Path

    from software_factory.roles.role_result import Streamed


class ModelUse(BaseModel):
    """The tokens used with one model, and what they cost (FR-46, FR-591-1).

    Read from the `modelUsage` in Claude Code's result by its camelCase names, and that
    object holds more keys than these. Written to the agent list and the model call
    list by the names here, and read back from the agent list by them.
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

    def __add__(self, other: ModelUse) -> ModelUse:
        return ModelUse(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_input_tokens=self.cache_read_input_tokens
            + other.cache_read_input_tokens,
            cache_creation_input_tokens=self.cache_creation_input_tokens
            + other.cache_creation_input_tokens,
            web_search_requests=self.web_search_requests + other.web_search_requests,
            cost_usd=self.cost_usd + other.cost_usd,
        )


MODEL_USES = TypeAdapter(dict[str, ModelUse])


def summed_uses(uses: Iterable[dict[str, ModelUse]]) -> dict[str, ModelUse]:
    summed: dict[str, ModelUse] = {}
    for models in uses:
        for model, use in models.items():
            summed[model] = summed[model] + use if model in summed else use
    return summed


class AgentListEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    agent: str
    resumed: bool
    # The fix request's ID (FR-753-1). None for the issue's work, and outside a run.
    fix_request: str | None = None
    # The transcript is `<session_id>.jsonl`, in the run folder's transcripts. None when
    # the role stopped before Claude Code sent its result, other than a `cut_off` one.
    session_id: str | None
    # The result's subtype, such as `success` or `error_max_turns`, or `no_result`, or
    # `stopped_by_workflow` when the workflow stopped the role before Claude Code sent
    # its result, or `cut_off` when a machine stop kept the start out of the list, and
    # its entry was made from its transcript.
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
    # The tokens of context this start or resume used (FR-806-2): the largest input of
    # any one of the replies that `replies` counts, cache reads and writes included.
    # None when no reply gave its input, or in a line written without it.
    context_used: int | None = None
    # Meets FR-806-3. None for every start and resume but the implementer's first start,
    # and in a line written without it.
    context_budget: int | None = None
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

    def past_context_budget(self) -> bool:
        if self.context_used is None or self.context_budget is None:
            return False
        return self.context_used > self.context_budget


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


def recorded_entries(agent_list: Path) -> list[AgentListEntry]:
    """Each line of the list, or none when there's no list.

    A line that doesn't fit `AgentListEntry` is left out, such as a last line a machine
    stop cut off.
    """
    if not agent_list.is_file():
        return []
    entries = []
    for line in agent_list.read_bytes().splitlines():
        try:
            entries.append(AgentListEntry.model_validate_json(line))
        except ValidationError:
            continue
    return entries


def stopped_entry(
    agent: str, *, resumed: bool, turn_budget: int, streamed: Streamed
) -> AgentListEntry:
    return AgentListEntry(
        agent=agent,
        resumed=resumed,
        session_id=None,
        ended="stopped_by_workflow",
        error=None,
        turns=None,
        replies=len(streamed.reply_ids),
        turn_budget=turn_budget,
        context_used=streamed.context_used,
        cost_usd=None,
        models=None,
        duration_ms=None,
        result=None,
    )
