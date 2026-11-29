"""The run folder's list of each review, and the ID of each finding in it (FR-63)."""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, JsonValue

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.github.pull_request import NumberedFinding
    from software_factory.roles.definition import ResultModel


class ReviewListEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # 1 for the review command, which reviews as a run's first round does.
    round_number: int
    reviewer: str
    # What the reviewer handed back, as its result schema holds it.
    result: JsonValue
    # Each finding's ID, with where the finding is in `result` as a JSON Pointer,
    # such as `/findings/0`.
    finding_ids: dict[str, str]


def review_entry(
    round_number: int,
    reviewer: str,
    result: ResultModel,
    findings: Sequence[NumberedFinding],
) -> ReviewListEntry:
    """The entry for one reviewer's review. `findings` holds that review's findings."""
    return ReviewListEntry(
        round_number=round_number,
        reviewer=reviewer,
        result=result.model_dump(mode="json"),
        finding_ids={n.finding_id: n.finding.in_result for n in findings},
    )


def add_review(review_list: Path | None, entry: ReviewListEntry) -> None:
    """Adds the entry to the end of the list, one JSON object a line.

    One line for each review as it ends, so a run that stops partway keeps the
    reviews before it. Does nothing when `review_list` is None, which keeps no list.
    """
    if review_list is None:
        return
    with review_list.open("a", encoding="utf-8") as file:
        file.write(entry.model_dump_json() + "\n")
