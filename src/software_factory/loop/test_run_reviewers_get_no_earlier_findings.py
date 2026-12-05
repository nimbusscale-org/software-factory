"""Tests that a run's reviewers get no part about findings from earlier rounds, since a
run has one round."""

from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    ISSUE_BODY,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path


def test_run_reviewers_get_no_earlier_findings(remote: Path, tmp_path: Path) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    assert not roles.turns
    [quality_prompt] = roles.prompts_of(QUALITY_REVIEWER)
    [doc_prompt] = roles.prompts_of(DOC_REVIEWER)
    for prompt in (quality_prompt, doc_prompt):
        # TR-21.
        assert ISSUE_BODY.strip() in prompt
        assert "earlier_findings" not in prompt
        assert "earlier round" not in prompt.lower()
