import json
from typing import TYPE_CHECKING

from software_factory.github.review_findings import NumberedFinding, ReviewerFinding
from software_factory.loop.fact_check import apply_fact_check
from software_factory.loop.messages import (
    EarlierOutcomes,
    ReviewedWork,
    TaskIssue,
    findings_message,
    reviewer_message,
)
from software_factory.loop.review_list import add_entry, check_entry
from software_factory.loop.reviewers import REVIEWERS
from software_factory.loop.rounds import findings_to_give
from software_factory.review.pull_request import PullRequestToReview
from software_factory.review.review import Review
from software_factory.roles.fact_checker import (
    FactCheckerResult,
    OpenFinding,
    SettledFinding,
)

if TYPE_CHECKING:
    from pathlib import Path

EVIDENCE = "Read issue #12, whose state is CLOSED."


def to_check(finding_id: str, reviewer: str = "quality reviewer") -> NumberedFinding:
    return NumberedFinding(
        finding_id=finding_id,
        finding=ReviewerFinding(
            reviewer=reviewer,
            file="docs/blueprints/tiles.md",
            line=4,
            label="V1",
            mark="to_check",
            problem=f"Check issue #12 is closed ({finding_id}).",
            details=(("Why this label", "It turns on GitHub."),),
            in_result="/findings/0",
        ),
    )


def settled(finding_id: str, label: str, mark: str) -> SettledFinding:
    return SettledFinding.model_validate(
        {
            "finding_id": finding_id,
            "label": label,
            "label_reason": "The change retires the blueprint.",
            "mark": mark,
            "evidence": EVIDENCE,
        }
    )


def still_open(finding_id: str) -> OpenFinding:
    return OpenFinding(
        finding_id=finding_id,
        tried="Read issue #12.",
        why_open="Only the owner knows whether it's done.",
        what_to_check="Ask the owner.",
    )


def result(
    *settled_findings: SettledFinding, open_ids: tuple[str, ...] = ()
) -> FactCheckerResult:
    return FactCheckerResult(
        status="done",
        reason="Checked each finding.",
        settled=list(settled_findings),
        still_open=[still_open(finding_id) for finding_id in open_ids],
    )


ROUND = [to_check("R1-1"), to_check("R1-2"), to_check("R1-3"), to_check("R1-4")]


def test_settled_finding_counts_with_the_fact_checkers_label_and_mark() -> None:
    checked = apply_fact_check(
        ROUND,
        result(
            settled("R1-1", "F3", "important"),
            settled("R1-2", "F7", "dropped"),
            settled("R1-3", "N2", "pre_existing"),
            open_ids=("R1-4",),
        ),
    ).counted()

    marks = {n.finding_id: (n.finding.label, n.finding.mark) for n in checked}
    # FR-113.
    assert marks == {
        "R1-1": ("F3", "important"),
        "R1-3": ("N2", "pre_existing"),
        "R1-4": ("V1", "to_check"),
    }
    # FR-112: a finding the fact checker left open stays as its review reported it.
    [open_finding] = [n for n in checked if n.finding_id == "R1-4"]
    assert open_finding == ROUND[3]


def counted_after(settled_finding: SettledFinding) -> list[NumberedFinding]:
    """The findings FR-113 counts, after the fact checker settles R1-1 alone."""
    return apply_fact_check(ROUND[:1], result(settled_finding)).counted()


def test_finding_the_fact_checker_marked_important_reaches_the_implementer() -> None:
    checked = counted_after(settled("R1-1", "F3", "important"))

    given = findings_to_give(checked)
    # FR-113.
    assert [n.finding_id for n in given] == ["R1-1"]


def test_finding_the_fact_checker_dropped_is_no_finding_to_check() -> None:
    checked = counted_after(settled("R1-1", "F7", "dropped"))

    # FR-113.
    assert checked == []


def test_implementer_gets_the_evidence_with_a_finding_the_fact_checker_marked() -> None:
    checked = apply_fact_check(
        ROUND[:2],
        result(settled("R1-1", "F3", "important"), open_ids=("R1-2",)),
    ).counted()

    message = findings_message(findings_to_give(checked))

    # FR-114.
    assert "### R1-1, an important finding" in message
    assert "The review labeled it V1, and the fact checker labeled it F3." in message
    assert (
        "**What the fact checker ran or read, and what that showed:**\n\n> Read issue"
        " #12, whose state is CLOSED."
    ) in message
    assert "**Why the fact checker's label fits:**\n\n> The change retires" in message


def test_evidence_that_quotes_a_heading_stays_inside_its_finding() -> None:
    evidence = "Read issue #12, whose body says:\n\n## Design\n\n- Deal 7 tiles."
    checked = counted_after(
        settled("R1-1", "F3", "important").model_copy(update={"evidence": evidence})
    )

    message = findings_message(findings_to_give(checked))

    # Bug: evidence that quoted a Markdown heading split its finding in the
    # implementer's message.
    assert "> Read issue #12, whose body says:\n>\n> ## Design\n>\n> - Deal" in message
    assert "\n## Design" not in message


def test_review_command_prints_the_evidence_with_a_marked_finding() -> None:
    checked = counted_after(settled("R1-1", "F3", "important"))
    pull_request = PullRequestToReview.model_validate(
        {
            "id": "PR_5",
            "number": 5,
            "url": "https://github.com/example-org/example-repo/pull/5",
            "baseRefName": "main",
            "closingIssuesReferences": {"totalCount": 0, "nodes": []},
        }
    )
    review = Review(
        pull_request=pull_request,
        reviewers=REVIEWERS,
        given=findings_to_give(checked),
        still_open=[],
        comment="The review's comment.",
    )

    # FR-114.
    assert (
        "**What the fact checker ran or read, and what that showed:**\n\n> Read issue"
        " #12,"
    ) in review.printed()


def test_reviewers_later_rounds_get_no_evidence() -> None:
    checked = counted_after(settled("R1-1", "F3", "important"))

    message = reviewer_message(
        ReviewedWork(TaskIssue("Tiles.")),
        checked,
        EarlierOutcomes({"R1-1"}, (), ()),
        checks_passed=True,
    )

    # TR-21: the evidence can quote a source a reviewer has no access to.
    assert "R1-1" in message
    assert EVIDENCE not in message


def test_run_folder_keeps_each_check_with_each_findings_reviewer(
    tmp_path: Path,
) -> None:
    review_list = tmp_path / "reviews.jsonl"
    given = [to_check("R2-1"), to_check("R2-3", reviewer="doc reviewer")]
    checked = result(settled("R2-1", "F3", "dropped"), open_ids=("R2-3",))

    add_entry(review_list, check_entry(2, checked, given))

    [entry] = [json.loads(line) for line in review_list.read_text().splitlines()]
    # FR-63.
    assert entry == {
        "round_number": 2,
        "checker": "fact checker",
        "result": checked.model_dump(mode="json"),
        "reviewers": {"R2-1": "quality reviewer", "R2-3": "doc reviewer"},
    }
