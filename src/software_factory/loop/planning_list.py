"""The run folder's list of the planner's and the plan reviewer's results (FR-155)."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, JsonValue

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from software_factory.roles.definition import ResultModel


class PlanningListEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    role: str
    # What the role handed back, as its result schema holds it.
    result: JsonValue
    # The ID of each concern the plan reviewer raised, with where the concern is in
    # `result` as a JSON Pointer, such as `/concerns/0`. The planner's answers name
    # each concern by this ID.
    concern_ids: dict[str, str]


def add_planning_entry(
    planning_list: Path | None,
    role: str,
    result: ResultModel,
    concern_ids: Mapping[str, str],
) -> None:
    """Adds the entry to the end of the list, one JSON object a line, so a run that
    stops partway keeps what the roles handed back before it stopped.

    Does nothing when `planning_list` is None, which keeps no list.
    """
    if planning_list is None:
        return
    entry = PlanningListEntry(
        role=role,
        result=result.model_dump(mode="json"),
        concern_ids=dict(concern_ids),
    )
    with planning_list.open("a", encoding="utf-8") as file:
        file.write(entry.model_dump_json() + "\n")
