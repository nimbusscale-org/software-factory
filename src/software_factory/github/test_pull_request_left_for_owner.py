import asyncio
from typing import TYPE_CHECKING

from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.github.issue import read_issue
from software_factory.github.pull_request import (
    RunRecord,
    description,
    open_pull_request,
)
from software_factory.github.review_findings import NumberedFinding
from software_factory.loop.findings import quality_reviewer_findings
from software_factory.roles.implementer import (
    ImplementerResult,
    MissingReason,
    UnmetCriterion,
)
from software_factory.roles.quality_reviewer import Finding, QualityReviewerResult

if TYPE_CHECKING:
    from software_factory.github.pull_request import PullRequest

TILES = FakeIssue(number=7, title="Add the tiles", body="## Why\n\nTiles.\n")
VERSION = "0123456789ab"

MISSING_REASON = MissingReason(
    decision="The deck holds 40 tiles.", suggested_reason="40 fills the table."
)
UNMET = UnmetCriterion(
    criterion="FR-0-1. The game shall deal five tiles to each player.",
    reason="The tile API sends only four tiles a player, so no test can show five.",
)

# Lists nothing that's left for the owner.
CLEAN_RESULT = ImplementerResult(
    status="done",
    reason="`make check` passed.",
    summary="Adds the tile deck and deals the tiles to each player.",
    declined=[],
    disagreements=[],
    decisions=[],
    missing_reasons=[],
    wrong_acceptance_tests=[],
    protected_files=[],
    unmet_criteria=[],
    how_fixed="",
    commit_message="Deal the tiles",
)


def run_record(result: ImplementerResult, *findings: NumberedFinding) -> RunRecord:
    return RunRecord(
        issue=asyncio.run(read_issue(FakeGitHub(issues=[TILES]), REPO, 7)),
        run_branch="factory/issue-7-20261124-213000",
        run_folder_name="20261124T213000Z-example-org-example-repo-7",
        last_result=result,
        declined=[],
        findings=findings,
        given=frozenset(),
        reviewers="the quality reviewer and the doc reviewer",
        put_back_acceptance_files=None,
        starts=[],
        protected_files=[],
    )


def with_lists(
    *,
    missing_reasons: list[MissingReason] | None = None,
    unmet_criteria: list[UnmetCriterion] | None = None,
) -> ImplementerResult:
    return CLEAN_RESULT.model_copy(
        update={
            "missing_reasons": missing_reasons or [],
            "unmet_criteria": unmet_criteria or [],
        }
    )


def to_check_finding() -> NumberedFinding:
    found = Finding.model_validate(
        {
            "file": "src/tiles.py",
            "line": 12,
            "label": "bug",
            "mark": "to_check",
            "problem": "Check the tile API sends 40 tiles.",
            "failure_case": "A deck of 0 tiles.",
            "label_reason": "It crashes.",
        }
    )
    result = QualityReviewerResult(
        status="done", reason="1 finding.", findings=[found], dropped=[]
    )
    [shared] = quality_reviewer_findings(result)
    return NumberedFinding(finding_id="R1-1", finding=shared)


def open_for(run: RunRecord) -> tuple[FakeGitHub, PullRequest]:
    github = FakeGitHub(issues=[TILES])
    opened = asyncio.run(open_pull_request(github, REPO, run, VERSION))
    return github, opened.pull_request


def issue_comments(github: FakeGitHub) -> list[str]:
    return github.comments.get(github.issue(TILES.number).id, [])


def test_description_lists_each_criterion_the_implementer_couldnt_meet() -> None:
    other = UnmetCriterion(
        criterion="FR-0-2. The game shall shuffle the deck before each deal.",
        reason="No test can show a shuffle is random.",
    )
    result = with_lists(unmet_criteria=[UNMET, other])

    text = description(run_record(result), VERSION)

    # FR-590-2.
    assert UNMET.criterion in text
    assert UNMET.reason in text
    assert other.criterion in text
    assert other.reason in text


def test_description_with_a_missing_reason_is_part_of_the_issue() -> None:
    listed = description(
        run_record(with_lists(missing_reasons=[MISSING_REASON])), VERSION
    )
    clean = description(run_record(CLEAN_RESULT), VERSION)

    # FR-603-1.
    assert "Part of #7" in listed
    assert "Closes #7" not in listed
    assert "Closes #7" in clean
    assert "Part of #7" not in clean


def test_description_with_an_unmet_criterion_is_part_of_the_issue() -> None:
    text = description(run_record(with_lists(unmet_criteria=[UNMET])), VERSION)

    # FR-603-1.
    assert "Part of #7" in text
    assert "Closes #7" not in text


def test_pr_that_leaves_a_missing_reason_sends_the_issue_to_needs_attention() -> None:
    result = with_lists(missing_reasons=[MISSING_REASON])

    github, pull_request = open_for(run_record(result))

    # FR-603-3.
    assert github.board.status_of(TILES) == "Needs attention"
    [comment] = issue_comments(github)
    # FR-590-5.
    assert MISSING_REASON.decision in comment
    assert pull_request.url in comment


def test_pr_that_leaves_an_unmet_criterion_sends_the_issue_to_needs_attention() -> None:
    github, pull_request = open_for(run_record(with_lists(unmet_criteria=[UNMET])))

    # FR-603-3.
    assert github.board.status_of(TILES) == "Needs attention"
    [comment] = issue_comments(github)
    # FR-590-5.
    assert UNMET.criterion in comment
    assert pull_request.url in comment


def test_issue_comment_lists_each_decision_and_criterion_left() -> None:
    result = with_lists(missing_reasons=[MISSING_REASON], unmet_criteria=[UNMET])

    github, pull_request = open_for(run_record(result))

    # FR-590-5: one comment lists them all.
    [comment] = issue_comments(github)
    assert MISSING_REASON.decision in comment
    assert UNMET.criterion in comment
    assert pull_request.url in comment


def test_issue_gets_both_comments_when_a_finding_to_check_is_left_too() -> None:
    result = with_lists(unmet_criteria=[UNMET])

    github, pull_request = open_for(run_record(result, to_check_finding()))

    comments = issue_comments(github)
    # FR-76, FR-590-5.
    assert len(comments) == 2
    [findings_comment] = [c for c in comments if "findings to check" in c]
    [left_comment] = [c for c in comments if UNMET.criterion in c]
    assert "**R1-1**" in findings_comment
    assert pull_request.url in findings_comment
    assert pull_request.url in left_comment


def test_pr_that_leaves_nothing_for_the_owner_is_ready_for_the_owner() -> None:
    github, _ = open_for(run_record(CLEAN_RESULT))

    # FR-603-2.
    assert github.board.status_of(TILES) == "In review"
    # FR-590-5.
    assert issue_comments(github) == []
