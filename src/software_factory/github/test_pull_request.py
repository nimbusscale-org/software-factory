import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.github.api import GitHubError
from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.github.issue import read_issue
from software_factory.github.pull_request import (
    OpenedPullRequestError,
    RunRecord,
    description,
    open_pull_request,
    review_comment,
)
from software_factory.github.review_findings import FixVerdict, NumberedFinding
from software_factory.loop.findings import quality_reviewer_findings
from software_factory.roles.agent_list import AgentListEntry
from software_factory.roles.implementer import (
    Decision,
    DeclinedFinding,
    DocCodeDisagreement,
    ImplementerResult,
    MissingReason,
    WrongAcceptanceTest,
)
from software_factory.roles.quality_reviewer import Finding, QualityReviewerResult

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue

    from software_factory.github.pull_request import PullRequest

TILES = FakeIssue(number=7, title="Add the tiles", body="## Why\n\nTiles.\n")
RUN_BRANCH = "factory/issue-7-20261124-213000"
VERSION = "0123456789ab"
RUN_FOLDER = "20261124T213000Z-example-org-example-repo-7"

LAST_RESULT = ImplementerResult(
    status="done",
    reason="`make check` passed.",
    summary="Adds the tile deck and deals four tiles to each player.",
    declined=[],
    disagreements=[
        DocCodeDisagreement(
            item_id="FR-3",
            code="`deal` in `src/tiles.py`",
            disagreement="FR-3 says five tiles, and the code deals four.",
        )
    ],
    decisions=[
        Decision(
            text="Deal the tiles at the start.",
            unclear="Whether a player who joins late gets tiles.",
            decision="A late player gets four tiles, like the others.",
        )
    ],
    missing_reasons=[
        MissingReason(decision="The deck holds 40 tiles.", suggested_reason=None)
    ],
    wrong_acceptance_tests=[
        WrongAcceptanceTest(
            file="tests/test_deal.py",
            test="test_deals_five_tiles",
            reason="FR-3 says four tiles.\n\nThe test expects five.",
        )
    ],
    unmet_criteria=[],
    commit_message="Deal the tiles",
)
# Lists nothing under FR-21 or FR-590-2.
NOTHING_LEFT = LAST_RESULT.model_copy(update={"missing_reasons": []})


def finding(finding_id: str, mark: str, problem: str) -> NumberedFinding:
    found = Finding.model_validate(
        {
            "file": "src/tiles.py",
            "line": 12,
            "label": "bug",
            "mark": mark,
            "problem": problem,
            "failure_case": "A deck of 0 tiles.",
            "label_reason": "It crashes.",
        }
    )
    result = QualityReviewerResult(
        status="done", reason="1 finding.", findings=[found], dropped=[]
    )
    [shared] = quality_reviewer_findings(result)
    return NumberedFinding(finding_id=finding_id, finding=shared)


IMPORTANT = finding("R1-1", "important", "The deal skips the last player.")
NIT_GIVEN = finding("R1-2", "nit", "The loop could be a comprehension.")
OLD_BUG = finding("R1-3", "pre_existing", "The shuffle isn't seeded.")
NIT_LAST_ROUND = finding("R2-1", "nit", "A name could be clearer.")
TO_CHECK = finding("R2-2", "to_check", "Check the tile API sends 40 tiles.")


def record(*findings: NumberedFinding) -> RunRecord:
    return RunRecord(
        issue=asyncio.run(read_issue(FakeGitHub(issues=[TILES]), REPO, 7)),
        run_branch=RUN_BRANCH,
        run_folder_name=RUN_FOLDER,
        last_result=LAST_RESULT,
        declined=[DeclinedFinding(finding_id="R1-2", reason="It reads better.")],
        findings=findings,
        given=frozenset({"R1-1", "R1-2"}),
        reviewers="the quality reviewer and the doc reviewer",
        put_back_acceptance_files=None,
        starts=[],
    )


def start(
    agent: str, *, resumed: bool, replies: int, turn_budget: int
) -> AgentListEntry:
    return AgentListEntry(
        agent=agent,
        resumed=resumed,
        session_id="session-1",
        ended="success",
        error=None,
        turns=replies,
        replies=replies,
        turn_budget=turn_budget,
        cost_usd=0.5,
        duration_ms=1000,
        result=None,
    )


def open_for(run: RunRecord) -> tuple[FakeGitHub, PullRequest]:
    github = FakeGitHub(issues=[TILES])
    opened = asyncio.run(open_pull_request(github, REPO, run, VERSION))
    return github, opened.pull_request


def test_opens_the_pr_from_the_run_branch_with_the_issues_title() -> None:
    github, pull_request = open_for(record(IMPORTANT))

    [opened] = github.pull_requests
    # FR-15.
    assert (opened.base, opened.head, opened.title) == ("main", RUN_BRANCH, TILES.title)
    assert opened.body == description(record(IMPORTANT), VERSION)
    assert pull_request.number == opened.number


def test_description_names_the_issue_and_holds_the_implementers_text() -> None:
    text = description(record(IMPORTANT, NIT_GIVEN), VERSION)

    # FR-603-1: LAST_RESULT lists a missing reason.
    assert text.startswith("Part of #7\n\n")
    # FR-17.
    assert LAST_RESULT.summary in text
    # FR-19.
    assert "**FR-3**, in `deal` in `src/tiles.py`: FR-3 says five tiles" in text
    # FR-20.
    assert "> Deal the tiles at the start." in text
    assert "Whether a player who joins late gets tiles." in text
    assert "A late player gets four tiles" in text
    # FR-21.
    assert "What's the reason for this decision?\n\n  > The deck holds 40" in text
    assert "no reason to suggest" in text
    # FR-74.
    assert (
        "## Acceptance tests the implementer thinks are wrong\n\n"
        "- `test_deals_five_tiles`, in `tests/test_deal.py`: FR-3 says four tiles."
        "\n  \n  The test expects five.\n"
    ) in text


def test_description_lists_each_declined_finding_with_its_reason() -> None:
    text = description(record(IMPORTANT, NIT_GIVEN), VERSION)

    # FR-18.
    assert "**R1-2**, `src/tiles.py:12`: The loop could be a comprehension." in text
    assert "Declined because: It reads better." in text


def test_declined_finding_no_review_reported_is_still_listed() -> None:
    text = description(record(IMPORTANT), VERSION)

    # FR-18.
    assert "**R1-2**, no review reported a finding with this ID." in text


def test_description_gives_the_implementers_suggested_reason() -> None:
    reason = MissingReason(
        decision="The deck holds 40 tiles.", suggested_reason="40 fills the table."
    )
    result = LAST_RESULT.model_copy(update={"missing_reasons": [reason]})

    text = description(replace(record(IMPORTANT), last_result=result), VERSION)

    # FR-21.
    assert "The implementer suggests: 40 fills the table." in text


def test_text_with_a_blank_line_stays_in_its_list_item() -> None:
    decision = Decision(
        text="Deal the tiles.\n\nA late player waits.",
        unclear="Who deals.\n\nAnd when.",
        decision="The host deals.",
    )
    result = LAST_RESULT.model_copy(update={"decisions": [decision]})

    text = description(replace(record(IMPORTANT), last_result=result), VERSION)

    quoted = "  > Deal the tiles.\n  >\n  > A late player waits."
    # Bug: a blank line in a decision's text ended its list item early.
    assert quoted in text
    assert "It left unclear: Who deals.\n  \n  And when." in text


def test_description_leaves_out_empty_lists() -> None:
    result = LAST_RESULT.model_copy(
        update={
            "disagreements": [],
            "decisions": [],
            "missing_reasons": [],
            "wrong_acceptance_tests": [],
            "unmet_criteria": [],
        }
    )
    run = record(IMPORTANT)
    empty = replace(run, last_result=result, declined=[])

    # FR-603-1, FR-17, FR-33, FR-42.
    assert description(empty, VERSION) == (
        f"Closes #7\n\n{LAST_RESULT.summary}\n\n"
        "Made by factory version `0123456789ab`.\n\n"
        "The run's transcripts are in the run folder"
        " `20261124T213000Z-example-org-example-repo-7`.\n"
    )


def test_description_names_the_factory_version() -> None:
    text = description(record(IMPORTANT), VERSION)

    # FR-33.
    assert "\n\nMade by factory version `0123456789ab`.\n" in text


def test_description_names_the_run_folder() -> None:
    text = description(record(IMPORTANT), VERSION)

    # FR-42.
    assert "run folder `20261124T213000Z-example-org-example-repo-7`" in text


def test_comment_lists_the_findings_the_implementer_didnt_get() -> None:
    comment = review_comment(record(IMPORTANT, NIT_GIVEN, OLD_BUG, NIT_LAST_ROUND))

    # FR-25.
    assert "**R1-3**, a pre-existing finding" in comment
    assert "`src/tiles.py:12`: A name could be clearer." in comment
    assert "R1-1" not in comment
    assert "R1-2" not in comment


def test_comment_lists_findings_to_check() -> None:
    comment = review_comment(record(IMPORTANT, TO_CHECK))

    # FR-30.
    assert "**R2-2**, from the quality reviewer, `src/tiles.py:12`: Check" in comment


def test_comment_names_the_reviewer_of_each_finding() -> None:
    comment = review_comment(record(IMPORTANT, OLD_BUG, NIT_LAST_ROUND, TO_CHECK))

    # FR-62.
    assert "**R1-3**, a pre-existing finding from the quality reviewer," in comment
    assert "**R2-1**, a nit from the quality reviewer," in comment
    assert "**R2-2**, from the quality reviewer," in comment


def test_comment_says_none_for_an_empty_list() -> None:
    comment = review_comment(record(IMPORTANT))

    # FR-25, FR-30, FR-448-1, FR-528-3: each list says None. when it lists nothing.
    assert comment.count("None.") == 4


def test_comment_lists_each_start_and_resume_past_its_turn_budget() -> None:
    starts = [
        start("implementer", resumed=False, replies=40, turn_budget=40),
        start("quality reviewer", resumed=False, replies=12, turn_budget=10),
        start("implementer", resumed=True, replies=41, turn_budget=40),
    ]

    comment = review_comment(replace(record(IMPORTANT), starts=starts))

    # FR-528-3: a start that took as many turns as its turn budget isn't listed.
    assert (
        "- The quality reviewer, started: 12 turns, past its turn budget of 10.\n"
        "- The implementer, resumed: 41 turns, past its turn budget of 40.\n"
    ) in comment
    assert comment.count("past its turn budget") == 2


def test_comment_lists_a_verdict_the_fix_validator_didnt_accept() -> None:
    verdict = FixVerdict(accepted=False, reason="It still skips the last player.")
    rejected = replace(
        IMPORTANT, finding=replace(IMPORTANT.finding, fix_verdict=verdict)
    )

    comment = review_comment(record(rejected))

    verdicts = comment.split("## The fix validator's verdicts\n", 1)[1]
    # FR-62.
    assert "- **R1-1**, from the quality reviewer," in verdicts
    # FR-448-1.
    assert "Not accepted: It still skips the last player." in verdicts


def test_pr_gets_the_review_comment() -> None:
    run = record(IMPORTANT, TO_CHECK)
    github, pull_request = open_for(run)

    # FR-89.
    assert github.comments[pull_request.id] == [review_comment(run)]


def test_pr_with_no_finding_to_check_is_ready_for_the_owner() -> None:
    no_wrong_test = NOTHING_LEFT.model_copy(update={"wrong_acceptance_tests": []})
    github, _ = open_for(replace(record(IMPORTANT, OLD_BUG), last_result=no_wrong_test))

    # FR-603-2.
    assert github.board.status_of(TILES) == "In review"


def test_pr_with_a_finding_to_check_needs_the_owner() -> None:
    github, _ = open_for(record(IMPORTANT, TO_CHECK))

    # FR-29.
    assert github.board.status_of(TILES) == "Needs attention"


def test_issue_whose_pr_has_a_finding_to_check_gets_a_comment_on_why() -> None:
    run = record(IMPORTANT, OLD_BUG, TO_CHECK)
    github, pull_request = open_for(replace(run, last_result=NOTHING_LEFT))

    [comment] = github.comments[github.issue(TILES.number).id]
    # FR-76.
    assert "waits on the owner because of these findings to check" in comment
    assert pull_request.url in comment
    assert "**R2-2**, from the quality reviewer, `src/tiles.py:12`: Check" in comment
    assert "R1-1" not in comment
    assert "R1-3" not in comment


def test_issue_whose_pr_has_no_finding_to_check_gets_no_comment() -> None:
    run = record(IMPORTANT, OLD_BUG)
    github, _ = open_for(replace(run, last_result=NOTHING_LEFT))

    # FR-76, FR-590-5.
    assert github.issue(TILES.number).id not in github.comments


def test_failed_comment_on_the_issue_still_moves_it_to_needs_attention() -> None:
    github = FakeGitHub(issues=[TILES])
    issue_id = github.issue(TILES.number).id

    async def failing_issue_comment(
        query: str, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        if "AddComment" in query and variables["subjectId"] == issue_id:
            return {"data": {"unexpected": True}}
        return await github(query, variables)

    with pytest.raises(OpenedPullRequestError):
        asyncio.run(
            open_pull_request(
                failing_issue_comment, REPO, record(IMPORTANT, TO_CHECK), VERSION
            )
        )
    # Bug: a failed comment on the issue kept the issue from moving on the board.
    assert github.board.status_of(TILES) == "Needs attention"


def test_failed_move_on_the_board_still_comments_on_the_issue() -> None:
    github = FakeGitHub(issues=[TILES], broken={"SetItemStatus"})

    run = replace(record(TO_CHECK), last_result=NOTHING_LEFT)
    with pytest.raises(OpenedPullRequestError, match="doesn't fit its schema"):
        asyncio.run(open_pull_request(github, REPO, run, VERSION))
    # Bug: a failed move on the board kept the comment off the issue.
    [comment] = github.comments[github.issue(TILES.number).id]
    assert "waits on the owner" in comment


def test_pr_reply_that_doesnt_fit_its_schema_ends_the_run() -> None:
    github = FakeGitHub(issues=[TILES], broken={"CreatePullRequest"})

    # TR-33.
    with pytest.raises(GitHubError, match="doesn't fit its schema"):
        asyncio.run(open_pull_request(github, REPO, record(IMPORTANT), VERSION))
    assert github.board.status_of(TILES) is None


def test_failure_after_the_pr_opens_says_the_pr_is_open() -> None:
    github = FakeGitHub(issues=[TILES], broken={"AddComment"})

    # TR-33.
    with pytest.raises(OpenedPullRequestError, match="opened its PR") as error:
        asyncio.run(open_pull_request(github, REPO, record(IMPORTANT), VERSION))
    [opened] = github.pull_requests
    assert error.value.pull_request.number == opened.number
