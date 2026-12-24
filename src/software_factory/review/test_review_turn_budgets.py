from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    doc_reviewer_turn,
    push_settings,
    quality_reviewer_turn,
)
from software_factory.review.test_review import open_pull_request, start_review
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path


def test_review_command_gives_each_reviewer_150_percent_of_its_turn_budget(
    author: Path, remote: Path
) -> None:
    push_settings(author, "[turn_budgets]\nquality_reviewer = 9\ndoc_reviewer = 5\n")
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])

    start_review(open_pull_request(author), roles, remote)

    assert not roles.turns
    # FR-528-1, FR-528-2: each reviewer gets the cap, rounded down.
    assert [options.max_turns for options in roles.options_of(QUALITY_REVIEWER)] == [13]
    assert [options.max_turns for options in roles.options_of(DOC_REVIEWER)] == [7]
