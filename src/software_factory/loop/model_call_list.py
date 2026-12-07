"""The run folder's list of what the model calls of each job done by code, not by an
agent, used and cost (FR-591-1)."""

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from claude_agent_sdk import ResultMessage

from software_factory.roles.agent_list import model_uses, summed_uses

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message

    from software_factory.loop.job_list import JobKind
    from software_factory.roles.agent_list import ModelUse
    from software_factory.roles.run import Query


@dataclass
class ModelCalls:
    """Makes a job's model calls with `query`, and keeps what each one used and cost as
    its result comes in. So a call whose answer the job then refuses, or that comes
    before a call that fails, still counts."""

    query: Query
    results: int = 0
    # Each result's `modelUsage`, or {} when it doesn't fit `ModelUse`.
    uses: list[dict[str, ModelUse]] = field(default_factory=list)
    # Each result's `total_cost_usd` summed, which holds the cost of a result whose
    # `modelUsage` doesn't fit too.
    cost_usd: float = 0.0

    async def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        async for message in self.query(prompt=prompt, options=options):
            if isinstance(message, ResultMessage):
                self.results += 1
                self.uses.append(model_uses(message.model_usage) or {})
                self.cost_usd += message.total_cost_usd or 0.0
            yield message


def add_model_calls(
    model_call_list: Path | None, job: JobKind, calls: ModelCalls
) -> None:
    """Adds the job's line to the end of the list, one JSON object a line.

    Does nothing when no call sent a result, or when `model_call_list` is None, which
    keeps no list.
    """
    if model_call_list is None or calls.results == 0:
        return
    models = summed_uses(calls.uses)
    line = {
        "job": job,
        "models": {model: use.model_dump() for model, use in models.items()},
        "cost_usd": calls.cost_usd,
    }
    with model_call_list.open("a", encoding="utf-8") as file:
        file.write(json.dumps(line) + "\n")
