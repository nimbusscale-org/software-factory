"""Tests of the doc reviewer's prompt in the review command, on a PR that closes a
sub-issue."""

from typing import TYPE_CHECKING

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

    from claude_agent_sdk import ClaudeAgentOptions

# The issue `open_pull_request` adds next to the one the PR closes.
PARENT_NUMBER = 8
# The first sentence of the text the issue gives for a sub-issue's doc reviewer.
SUB_ISSUE_TEXT = "The change's task issue is a sub-issue: one piece of a larger change."


def system_prompt(options: ClaudeAgentOptions) -> str:
    prompt = options.system_prompt
    assert isinstance(prompt, dict)
    return str(prompt.get("append"))


def test_doc_reviewer_of_a_pr_that_closes_a_sub_issue_is_told_to_check_only_its_work(
    author: Path, remote: Path
) -> None:
    github = open_pull_request(author)
    github.issue(ISSUE_NUMBER).parent = PARENT_NUMBER
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])

    start_review(github, roles, remote)

    [options] = roles.options_of(DOC_REVIEWER)
    prompt = system_prompt(options)
    # FR-168, TD-69: the text is in step 4 of the doc reviewer's prompt.
    step_4 = prompt.index("## Step 4: Find the source")
    assert step_4 < prompt.index(SUB_ISSUE_TEXT) < prompt.index("## Step 5")
