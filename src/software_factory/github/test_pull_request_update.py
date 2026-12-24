"""Tests of bringing a run's PR up to date with a continuation's work."""

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.github.fake_github import REPO
from software_factory.github.pull_request import (
    OpenedPullRequestError,
    PullRequestUpdate,
    description,
    update_pull_request,
)
from software_factory.github.pull_request_comment import fix_request_comment
from software_factory.github.review_findings import FixRequestFinding, FixVerdict
from software_factory.github.test_pull_request import (
    IMPORTANT,
    LAST_RESULT,
    TILES,
    TO_CHECK,
    VERSION,
    open_for,
    record,
)

if TYPE_CHECKING:
    from software_factory.github.fake_github import FakeGitHub

FIX_REQUEST = FixRequestFinding(
    "fix-request-1",
    ("Deal 7 tiles.",),
    FixVerdict(accepted=True, reason="Each player gets 7."),
)


def an_open_pr() -> tuple[FakeGitHub, PullRequestUpdate]:
    """A fake GitHub with a run's PR, and an update of the PR that has a finding to
    check."""
    opening = record(IMPORTANT)
    github, pull_request = open_for(opening)
    result = LAST_RESULT.model_copy(update={"summary": "Deals 7 tiles."})
    return github, PullRequestUpdate(
        record=replace(opening, last_result=result, findings=[TO_CHECK]),
        pull_request=pull_request,
        fix_request=FIX_REQUEST,
        how_fixed="The deal counts to 7.",
        decline_reason=None,
        put_back_acceptance_files=None,
        starts=[],
    )


def test_failed_description_stops_none_of_the_other_changes() -> None:
    github, update = an_open_pr()
    github.broken.add("UpdatePullRequest")
    before = len(github.comments[update.pull_request.id])

    with pytest.raises(OpenedPullRequestError) as error:
        asyncio.run(update_pull_request(github, REPO, update, VERSION))

    # FR-744-15: the continuation put its work on the PR, and opened none.
    assert "brought its PR up to date" in str(error.value)
    assert "opened its PR" not in str(error.value)
    # FR-429-2.
    assert [change.error is None for change in error.value.changes].count(False) == 1
    # FR-744-5, FR-744-6.
    assert len(github.comments[update.pull_request.id]) == before + 1
    assert github.board.status_of(TILES) == "Needs attention"


def test_comments_on_the_issue_say_the_pr_was_brought_up_to_date() -> None:
    github, update = an_open_pr()
    issue_id = github.issue(TILES.number).id
    before = len(github.comments[issue_id])

    asyncio.run(update_pull_request(github, REPO, update, VERSION))

    [opened] = github.pull_requests
    # FR-744-4.
    assert opened.body == description(update.record, VERSION)
    waits, left = github.comments[issue_id][before:]
    # FR-744-6, FR-76, FR-590-5.
    for comment in (waits, left):
        assert "brought its PR up to date" in comment
        assert update.pull_request.url in comment


def test_comment_gives_both_the_fixes_and_the_reason_for_a_declined_problem() -> None:
    _, update = an_open_pr()

    comment = fix_request_comment(replace(update, decline_reason="Blue isn't a rule."))

    # FR-744-5.
    assert "The deal counts to 7." in comment
    assert "Declined because: Blue isn't a rule." in comment
