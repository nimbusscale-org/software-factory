"""Tests of the doc reviewer's prompt in a run on an issue with no parent issue."""

from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path

# The first sentence of the section the doc reviewer gets for a sub-issue.
SUB_ISSUE_TEXT = "The change's task issue is a sub-issue: one piece of a larger change."
# The end of the paragraph the section would follow, and the start of the next one.
STEP_4_PARAGRAPHS = (
    "the docs as they stood before the\nchange.\n\nWhen the message says the change"
    " has no task issue"
)


def test_doc_reviewer_of_an_issue_with_no_parent_issue_gets_no_sub_issue_section(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    [options] = roles.options_of(DOC_REVIEWER)
    prompt = options.system_prompt
    assert isinstance(prompt, dict)
    appended = str(prompt.get("append"))
    # FR-167, TD-69.
    assert SUB_ISSUE_TEXT not in appended
    # TD-69: step 4 has neither the section nor its placeholder.
    assert "{{sub_issue}}" not in appended
    assert STEP_4_PARAGRAPHS in appended
