"""Tests that the review command's reviewers get no part about findings from earlier
rounds."""

from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    ISSUE_BODY,
    doc_reviewer_turn,
    quality_reviewer_turn,
)
from software_factory.review.test_review import open_pull_request, start_review
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path


def test_review_reviewers_get_no_earlier_findings(author: Path, remote: Path) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])

    start_review(open_pull_request(author), roles, remote)

    assert not roles.turns
    [quality_prompt] = roles.prompts_of(QUALITY_REVIEWER)
    [doc_prompt] = roles.prompts_of(DOC_REVIEWER)
    for prompt in (quality_prompt, doc_prompt):
        # TR-26.
        assert ISSUE_BODY.strip() in prompt
        assert "earlier_findings" not in prompt
        assert "earlier round" not in prompt.lower()
