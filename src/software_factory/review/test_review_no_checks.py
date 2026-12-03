from typing import TYPE_CHECKING

from software_factory.loop.conftest import doc_reviewer_turn, quality_reviewer_turn
from software_factory.review.test_review import open_pull_request, start_review
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path


def test_no_reviewer_is_told_checks_passed(author: Path, remote: Path) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])

    start_review(open_pull_request(author), roles, remote)

    for reviewer in (QUALITY_REVIEWER, DOC_REVIEWER):
        [prompt] = roles.prompts_of(reviewer)
        # TR-26: the review command runs no check step, so no check passed.
        assert "make check" not in prompt
        assert "doc check" not in prompt.lower()
        assert "passed" not in prompt
