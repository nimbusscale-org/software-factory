import asyncio

from software_factory.github.fake_github import (
    REPO,
    FakeGitHub,
    FakeIssue,
    FakePullRequest,
)
from software_factory.github.issue import read_issue
from software_factory.github.pull_request import RunRecord, open_pull_request
from software_factory.github.review_findings import NumberedFinding
from software_factory.loop.findings import quality_reviewer_findings
from software_factory.roles.implementer import (
    ImplementerResult,
    MissingReason,
    WrongAcceptanceTest,
)
from software_factory.roles.quality_reviewer import Finding, QualityReviewerResult

TILES = FakeIssue(number=7, title="Add the tiles", body="## Why\n\nTiles.\n")
VERSION = "0123456789ab"

# Lists nothing that keeps the PR from being clean, nor anything left for the owner.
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


def run_record(
    result: ImplementerResult = CLEAN_RESULT,
    *,
    findings: tuple[NumberedFinding, ...] = (),
    put_back: list[str] | None = None,
) -> RunRecord:
    return RunRecord(
        issue=asyncio.run(read_issue(FakeGitHub(issues=[TILES]), REPO, 7)),
        run_branch="factory/issue-7-20261208-120000",
        run_folder_name="20261208T120000Z-example-org-example-repo-7",
        last_result=result,
        declined=[],
        findings=findings,
        given=frozenset(),
        reviewers="the quality reviewer and the doc reviewer",
        put_back_acceptance_files=put_back,
        starts=[],
        protected_files=[],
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


def opened_on(*, requires_merge_queue: bool, run: RunRecord) -> FakePullRequest:
    """Opens the run's PR on a fake GitHub, and hands back the fake's PR."""
    github = FakeGitHub(issues=[TILES], requires_merge_queue=requires_merge_queue)
    asyncio.run(open_pull_request(github, REPO, run, VERSION))
    [pull_request] = github.pull_requests
    return pull_request


def joins_merge_queue(pull_request: FakePullRequest) -> bool:
    """Whether GitHub adds the PR to the merge queue, at once or once its required
    checks pass."""
    return pull_request.in_merge_queue or pull_request.auto_merge


def test_clean_pr_joins_the_merge_queue_where_the_branch_requires_it() -> None:
    pull_request = opened_on(requires_merge_queue=True, run=run_record())

    # FR-590-1.
    assert joins_merge_queue(pull_request)


def test_clean_pr_that_is_part_of_its_issue_joins_the_merge_queue() -> None:
    missing = MissingReason(
        decision="The deck holds 40 tiles.", suggested_reason="40 fills the table."
    )
    result = CLEAN_RESULT.model_copy(update={"missing_reasons": [missing]})

    pull_request = opened_on(requires_merge_queue=True, run=run_record(result))

    # FR-590-1: a PR that leaves a missing reason for the owner (FR-603-3) is still
    # clean, since none of FR-29, FR-597-2 and FR-120 applies.
    assert joins_merge_queue(pull_request)


def test_clean_pr_makes_no_request_where_the_branch_doesnt_require_the_queue() -> None:
    pull_request = opened_on(requires_merge_queue=False, run=run_record())

    # FR-590-1.
    assert not pull_request.in_merge_queue
    assert not pull_request.auto_merge


def test_pr_with_a_finding_to_check_doesnt_join_the_merge_queue() -> None:
    run = run_record(findings=(to_check_finding(),))

    pull_request = opened_on(requires_merge_queue=True, run=run)

    # FR-590-1, FR-29.
    assert not pull_request.in_merge_queue
    assert not pull_request.auto_merge


def test_pr_with_a_put_back_acceptance_test_doesnt_join_the_merge_queue() -> None:
    run = run_record(put_back=["src/tiles/test_deal.py"])

    pull_request = opened_on(requires_merge_queue=True, run=run)

    # FR-590-1, FR-597-2.
    assert not pull_request.in_merge_queue
    assert not pull_request.auto_merge


def test_pr_with_a_wrong_acceptance_test_doesnt_join_the_merge_queue() -> None:
    wrong = WrongAcceptanceTest(
        file="src/tiles/test_deal.py",
        test="test_deals_five_tiles",
        reason="FR-3 says five tiles, and the test expects four.",
    )
    result = CLEAN_RESULT.model_copy(update={"wrong_acceptance_tests": [wrong]})

    pull_request = opened_on(requires_merge_queue=True, run=run_record(result))

    # FR-590-1, FR-120.
    assert not pull_request.in_merge_queue
    assert not pull_request.auto_merge
