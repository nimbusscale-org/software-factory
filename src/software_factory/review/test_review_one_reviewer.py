"""Tests of the review command when it's told to run one reviewer."""

import asyncio
from typing import TYPE_CHECKING

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.git.working_copy import Remote
from software_factory.github.fake_github import REPO
from software_factory.loop.conftest import doc_reviewer_turn
from software_factory.review.command import parse_request
from software_factory.review.review import ReviewServices, review_pull_request
from software_factory.review.test_review import PR_ID, PR_NUMBER, open_pull_request
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pathlib import Path


def test_review_told_to_run_the_doc_reviewer_runs_only_it(
    author: Path, remote: Path
) -> None:
    github = open_pull_request(author)
    roles = ScriptedQuery([doc_reviewer_turn()])
    request = parse_request(
        [f"{REPO.owner}/{REPO.name}", str(PR_NUMBER), "--reviewer", "doc-reviewer"]
    )
    services = ReviewServices(
        graphql=github,
        runner=RoleRunner(roles),
        remote=lambda repo: Remote(str(remote) if repo == REPO else ""),
        factory_version="0123456789ab",
        run_folder_name="20261203T230000Z-review-example-org-example-repo-5",
        review_list=None,
        role_users=FAKE_ROLE_USERS,
    )

    printed = asyncio.run(review_pull_request(request, services)).printed()

    # FR-170.
    assert [call.role for call in roles.calls] == [DOC_REVIEWER]
    # FR-170, FR-49: what it prints and posts names only the reviewer that ran.
    [comment] = github.comments[PR_ID]
    assert DOC_REVIEWER in comment
    assert "quality reviewer" not in comment
    assert "quality reviewer" not in printed
