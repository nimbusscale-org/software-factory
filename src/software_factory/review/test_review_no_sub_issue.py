"""Tests of the doc reviewer's prompt in the review command, on a PR that doesn't
close exactly one sub-issue."""

from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    doc_reviewer_turn,
    quality_reviewer_turn,
)
from software_factory.review.test_review import open_pull_request, start_review
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

# The issue `open_pull_request` adds next to the one the PR closes.
OTHER_ISSUE = 8
# The first sentence of the section the doc reviewer gets for a sub-issue.
SUB_ISSUE_TEXT = "The change's task issue is a sub-issue"


@pytest.mark.parametrize(
    ("closes", "parent"),
    [
        # One issue, with no parent issue.
        ([ISSUE_NUMBER], None),
        # No issue.
        ([], None),
        # More than one issue, one of them a sub-issue.
        ([ISSUE_NUMBER, OTHER_ISSUE], OTHER_ISSUE),
    ],
)
def test_doc_reviewer_of_a_pr_that_doesnt_close_one_sub_issue_gets_no_sub_issue_section(
    author: Path, remote: Path, closes: list[int], parent: int | None
) -> None:
    github = open_pull_request(author, closes=closes)
    github.issue(ISSUE_NUMBER).parent = parent
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])

    start_review(github, roles, remote)

    [options] = roles.options_of(DOC_REVIEWER)
    prompt = options.system_prompt
    assert isinstance(prompt, dict)
    # FR-168, TD-69.
    assert SUB_ISSUE_TEXT not in str(prompt.get("append"))
