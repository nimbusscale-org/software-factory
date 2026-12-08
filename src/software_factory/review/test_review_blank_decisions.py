from typing import TYPE_CHECKING

from software_factory.loop.conftest import doc_reviewer_turn, quality_reviewer_turn
from software_factory.review.test_review import PR_ID, open_pull_request, start_review
from software_factory.roles.decision_reviewer import DECISION_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path


def test_decision_reviewer_doesnt_review_a_blank_decisions_section(
    author: Path, remote: Path
) -> None:
    github = open_pull_request(author)
    [pull_request] = github.pull_requests
    pull_request.body = (
        "I added the tiles.\n\n## Decisions on open points\n\n\n"
        "## Different from the issue\n\n- The tiles are in TILES.md.\n"
    )
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])

    start_review(github, roles, remote)

    # FR-590-6: a section that holds only blank lines lists no decision.
    assert DECISION_REVIEWER not in {call.role for call in roles.calls}
    # FR-90.
    [comment] = github.comments[PR_ID]
    assert DECISION_REVIEWER not in comment
