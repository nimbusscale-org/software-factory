"""The run folder's list of each review, each fact check and each check of the fix
validator, and the ID of each finding in it.
"""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, JsonValue

from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fix_validator import FIX_VALIDATOR

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.github.review_findings import NumberedFinding
    from software_factory.roles.definition import ResultModel
    from software_factory.roles.fact_checker import FactCheckerResult
    from software_factory.roles.fix_validator import FixValidatorResult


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
    """The entry for one reviewer's review (FR-63). `findings` holds that review's
    findings."""
    return ReviewListEntry(
        round_number=round_number,
        reviewer=reviewer,
        result=result.model_dump(mode="json"),
        finding_ids={n.finding_id: n.finding.in_result for n in findings},
    )


class CheckListEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    round_number: int
    # The agent that checked, which tells the entry from a review's, since a review's
    # entry has `reviewer` in its place.
    checker: str
    # What the checker handed back, as its result schema holds it. It gives each
    # finding by its ID.
    result: JsonValue
    # The ID of each finding the checker was given, with the reviewer it came from.
    reviewers: dict[str, str]


def check_entry(
    round_number: int,
    result: FactCheckerResult,
    checked: Sequence[NumberedFinding],
) -> CheckListEntry:
    """The entry for one fact check (FR-63). `checked` holds the findings it was
    given."""
    return CheckListEntry(
        round_number=round_number,
        checker=FACT_CHECKER,
        result=result.model_dump(mode="json"),
        reviewers={n.finding_id: n.finding.reviewer for n in checked},
    )


def fix_check_entry(
    round_number: int,
    result: FixValidatorResult,
    checked: Sequence[NumberedFinding],
) -> CheckListEntry:
    """The entry for one check of the fix validator. `checked` holds the findings it
    was given."""
    return CheckListEntry(
        round_number=round_number,
        checker=FIX_VALIDATOR,
        result=result.model_dump(mode="json"),
        reviewers={n.finding_id: n.finding.reviewer for n in checked},
    )


def add_entry(
    review_list: Path | None, entry: ReviewListEntry | CheckListEntry
) -> None:
    """Adds the entry to the end of the list, one JSON object a line, so a run that
    stops partway keeps the reviews and checks of its earlier rounds.

    Does nothing when `review_list` is None, which keeps no list.
    """
    if review_list is None:
        return
    with review_list.open("a", encoding="utf-8") as file:
        file.write(entry.model_dump_json() + "\n")
