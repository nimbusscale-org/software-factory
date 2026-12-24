from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import (
    doc_reviewer_turn,
    push_settings,
    quality_reviewer_turn,
)
from software_factory.review.review import ReviewEndedError
from software_factory.review.test_review import open_pull_request, start_review
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path


def test_setting_that_isnt_valid_ends_without_a_review(
    author: Path, remote: Path
) -> None:
    push_settings(author, '[turn_budgets]\nquality_reviewer = "many"\n')
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])
    github = open_pull_request(author)

    # FR-64.
    with pytest.raises(ReviewEndedError, match=r"turn_budgets\.quality_reviewer"):
        start_review(github, roles, remote)

    # FR-94.
    assert roles.prompts_of(QUALITY_REVIEWER) == []
    assert not github.comments
