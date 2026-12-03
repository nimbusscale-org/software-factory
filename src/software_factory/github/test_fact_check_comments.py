import asyncio
from dataclasses import replace

from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.github.finding_lists import findings_comment
from software_factory.github.issue import read_issue
from software_factory.github.pull_request import (
    RunRecord,
    open_pull_request,
    review_comment,
)
from software_factory.github.review_findings import NumberedFinding, ReviewerFinding
from software_factory.loop.fact_check import CheckedFindings, apply_fact_check
from software_factory.roles.fact_checker import FactCheckerResult, SettledFinding
from software_factory.roles.implementer import ImplementerResult

TILES = FakeIssue(number=7, title="Add the tiles", body="## Why\n\nTiles.\n")

EVIDENCE = "Ran `curl -s https://tiles.example/deck | jq length`, which printed:\n\n38"

LAST_RESULT = ImplementerResult(
    status="done",
    reason="`make check` passed.",
    summary="Adds the tile deck.",
    declined=[],
    disagreements=[],
    decisions=[],
    missing_reasons=[],
    wrong_acceptance_tests=[],
    commit_message="Add the tile deck",
)


def to_check(finding_id: str, problem: str) -> NumberedFinding:
    return NumberedFinding(
        finding_id=finding_id,
        finding=ReviewerFinding(
            reviewer="quality reviewer",
            file="src/tiles.py",
            line=12,
            label="V1",
            mark="to_check",
            problem=problem,
            details=(("Why this label", "It turns on the tile API."),),
            in_result="/findings/0",
        ),
    )


DECK = to_check("R1-1", "Check the tile API sends 40 tiles.")
SEED = to_check("R1-2", "Check the shuffle's seed is the API's.")
NAME = to_check("R1-3", "Check the API calls them tiles.")
TEST_FILE = to_check("R1-4", "Check the deck the acceptance test expects is 40.")


def fact_checked(*settled: tuple[NumberedFinding, str, str]) -> CheckedFindings:
    """The findings, each settled by the fact checker with its label and mark."""
    result = FactCheckerResult(
        status="done",
        reason="Checked each finding.",
        settled=[
            SettledFinding.model_validate(
                {
                    "finding_id": numbered.finding_id,
                    "label": label,
                    "label_reason": f"The change added it, so {label} fits.",
                    "mark": mark,
                    "evidence": EVIDENCE,
                }
            )
            for numbered, label, mark in settled
        ],
        still_open=[],
    )
    return apply_fact_check([numbered for numbered, _, _ in settled], result)


CHECKED = fact_checked(
    (DECK, "F3", "important"),
    (SEED, "F7", "dropped"),
    (NAME, "N2", "nit"),
    (TEST_FILE, "F3", "to_check"),
)


def record(checked: CheckedFindings, given: frozenset[str]) -> RunRecord:
    return RunRecord(
        issue=asyncio.run(read_issue(FakeGitHub(issues=[TILES]), REPO, 7)),
        run_branch="factory/issue-7-20261124-213000",
        run_folder_name="20261124T213000Z-example-org-example-repo-7",
        last_result=LAST_RESULT,
        declined=[],
        findings=checked.findings,
        fact_dropped=checked.dropped,
        given=given,
        reviewers="the quality reviewer and the doc reviewer",
        passed_before=None,
        changed_acceptance_files=None,
        failing=None,
    )


def section(comment: str, heading: str) -> str:
    """The text of the comment's section under `heading`, up to the next one."""
    return comment.split(f"## {heading}\n\n", 1)[1].split("\n## ", 1)[0]


def test_pr_comment_lists_each_finding_the_fact_checker_settled() -> None:
    comment = review_comment(record(CHECKED, frozenset({"R1-1", "R1-3"})))

    settled = section(comment, "Findings the fact checker settled")
    # FR-115.
    assert (
        "- **R1-1**, from the quality reviewer, `src/tiles.py:12`, labeled V1 by its"
        " review and F3 by the fact checker, which made it an important finding:"
        " Check the tile API sends 40 tiles."
    ) in settled
    assert (
        "labeled V1 by its review and N2 by the fact checker, which made it a nit"
        in (settled)
    )
    assert "which made it a finding to check: Check the deck" in settled
    assert (
        "- **R1-2**, from the quality reviewer, `src/tiles.py:12`, labeled V1 by its"
        " review and F7 by the fact checker, which made it a dropped candidate"
    ) in settled
    assert "Why the fact checker's label fits: The change added it, so F3" in settled
    # FR-118.
    assert (
        settled.count("What the fact checker ran or read, and what that showed:") == 4
    )
    assert "jq length`, which printed:\n  \n  38" in settled


def test_each_list_with_a_finding_the_fact_checker_marked_gives_the_evidence() -> None:
    comment = review_comment(record(CHECKED, frozenset({"R1-1"})))

    not_given = section(
        comment, "Nits and pre-existing findings the implementer didn't get"
    )
    to_check_list = section(comment, "Findings to check")
    # FR-25, FR-30.
    assert "**R1-3**, a nit from the quality reviewer" in not_given
    assert "**R1-4**, from the quality reviewer" in to_check_list
    # FR-118.
    assert "What the fact checker ran or read, and what that showed: Ran `curl" in (
        not_given
    )
    assert "What the fact checker ran or read, and what that showed: Ran `curl" in (
        to_check_list
    )


def test_issue_comment_gives_the_evidence_with_a_finding_to_check() -> None:
    github = FakeGitHub(issues=[TILES])
    run = record(CHECKED, frozenset({"R1-1"}))

    asyncio.run(open_pull_request(github, REPO, run, "0123456789ab"))

    [comment] = github.comments[github.issue(TILES.number).id]
    # FR-76.
    assert "**R1-4**, from the quality reviewer" in comment
    # FR-118.
    assert "What the fact checker ran or read, and what that showed: Ran `curl" in (
        comment
    )


def test_review_command_comment_lists_each_finding_the_fact_checker_settled() -> None:
    comment = findings_comment(
        CHECKED.findings,
        {"R1-1"},
        fact_dropped=CHECKED.dropped,
        author="the PR's author",
    )

    settled = section(comment, "Findings the fact checker settled")
    # FR-115, FR-118.
    assert "**R1-1**, from the quality reviewer" in settled
    assert "**R1-2**, from the quality reviewer" in settled
    assert "What the fact checker ran or read, and what that showed" in settled


def test_finding_the_fact_checker_didnt_settle_comes_without_evidence() -> None:
    unchecked = replace(DECK, finding_id="R1-5")
    comment = review_comment(record(CheckedFindings([unchecked], []), frozenset()))

    # FR-30.
    assert "**R1-5**, from the quality reviewer" in section(
        comment, "Findings to check"
    )
    # FR-115.
    assert section(comment, "Findings the fact checker settled").startswith("None.")
    # FR-118.
    assert "What the fact checker ran or read" not in comment
