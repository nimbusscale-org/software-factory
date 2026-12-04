"""Tests of the doc reviewer's prompt in a run on a sub-issue."""

from typing import TYPE_CHECKING

from software_factory.github.fake_github import FakeGitHub, FakeIssue
from software_factory.loop.conftest import (
    ISSUE_BODY,
    ISSUE_NUMBER,
    doc_reviewer_turn,
    implementer_turn,
    quality_reviewer_turn,
    services,
    settled_plan_comment,
    start_run,
)
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions

PARENT_NUMBER = 3
# The first sentence of the text the issue gives for a sub-issue's doc reviewer.
SUB_ISSUE_TEXT = "The change's task issue is a sub-issue: one piece of a larger change."


def system_prompt(options: ClaudeAgentOptions) -> str:
    prompt = options.system_prompt
    assert isinstance(prompt, dict)
    return str(prompt.get("append"))


def test_doc_reviewer_of_a_sub_issue_is_told_to_check_only_its_work(
    remote: Path, tmp_path: Path
) -> None:
    github = FakeGitHub(
        issues=[
            FakeIssue(number=PARENT_NUMBER, title="Build the game", body="## Goal\n"),
            FakeIssue(
                number=ISSUE_NUMBER,
                title="Add the tiles",
                body=ISSUE_BODY,
                parent=PARENT_NUMBER,
            ),
        ]
    )
    github.comments[github.issue(ISSUE_NUMBER).id] = [settled_plan_comment()]
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(github, roles, remote, tmp_path / "home"))

    [doc_options] = roles.options_of(DOC_REVIEWER)
    prompt = system_prompt(doc_options)
    # FR-167, TD-69: the text is in step 4 of the doc reviewer's prompt.
    step_4 = prompt.index("## Step 4: Find the source")
    assert step_4 < prompt.index(SUB_ISSUE_TEXT) < prompt.index("## Step 5")
    [quality_options] = roles.options_of(QUALITY_REVIEWER)
    # TD-69: only the doc reviewer's prompt holds it.
    assert SUB_ISSUE_TEXT not in system_prompt(quality_options)
