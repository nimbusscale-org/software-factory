"""The run folder's list of the planner's and the plan reviewer's results
(FR-406-27)."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, JsonValue

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.roles.definition import ResultModel


class PlanningListEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # The role's name, such as PLANNER.
    role: str
    # What the role handed back, as its result schema holds it.
    result: JsonValue


def add_planning_entry(
    planning_list: Path | None, role: str, result: ResultModel
) -> None:
    """Adds the entry to the end of the list, one JSON object a line, so a plan command
    that stops partway keeps what the roles handed back before it stopped.

    Does nothing when `planning_list` is None, which keeps no list.
    """
    if planning_list is None:
        return
    entry = PlanningListEntry(role=role, result=result.model_dump(mode="json"))
    with planning_list.open("a", encoding="utf-8") as file:
        file.write(entry.model_dump_json() + "\n")
