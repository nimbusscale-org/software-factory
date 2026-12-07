"""The run folder's list of what the model calls of each job done by code, not by an
agent, used and cost (FR-591-1)."""

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.loop.job_list import JobKind
    from software_factory.roles.agent_list import ModelUse


def add_model_calls(
    model_call_list: Path | None, job: JobKind, models: dict[str, ModelUse]
) -> None:
    """Adds the job's line to the end of the list, one JSON object a line. `models`
    holds what all the job's calls used with each model, by the model's name.

    Does nothing when `model_call_list` is None, which keeps no list.
    """
    if model_call_list is None:
        return
    line = {
        "job": job,
        "models": {model: use.model_dump() for model, use in models.items()},
    }
    with model_call_list.open("a", encoding="utf-8") as file:
        file.write(json.dumps(line) + "\n")
