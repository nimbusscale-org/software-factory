from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.loop.conftest import doc_reviewer_turn, quality_reviewer_turn
from software_factory.review.test_review import (
    PR_ID,
    open_pull_request,
    start_review,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path


def test_comment_names_the_commit_the_factory_version_and_the_run_folder(
    author: Path, remote: Path
) -> None:
    roles = ScriptedQuery([quality_reviewer_turn([]), doc_reviewer_turn()])
    github = open_pull_request(author)

    start_review(github, roles, remote)

    [comment] = github.comments[PR_ID]
    # FR-93.
    assert run_git("rev-parse", "tiles", cwd=author).strip() in comment
    assert "0123456789ab" in comment
    assert "20261127T120000Z-review-example-org-example-repo-5" in comment
